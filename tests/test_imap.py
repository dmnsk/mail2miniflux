import dataclasses
import unittest

from mail2miniflux.imap import ImapMailbox

from .helpers import make_settings


class FakeConnection:
    def __init__(self):
        self.commands = []
        self.expunged = False

    def uid(self, command, *args):
        self.commands.append((command,) + args)
        return "OK", [b""]

    def expunge(self):
        self.expunged = True
        return "OK", [b""]

    def logout(self):
        return "BYE", [b""]


def open_mailbox(after_import, supports_move):
    imap = dataclasses.replace(make_settings().imap, after_import=after_import)
    mailbox = ImapMailbox(imap)
    mailbox._connection = FakeConnection()
    mailbox._supports_move = supports_move
    return mailbox


class DisposeTest(unittest.TestCase):
    def test_archive_uses_move_when_supported(self):
        mailbox = open_mailbox("archive", supports_move=True)
        mailbox.dispose(b"7")
        self.assertEqual(mailbox._connection.commands, [("MOVE", b"7", '"Processed"')])

    def test_archive_falls_back_to_copy_and_delete(self):
        mailbox = open_mailbox("archive", supports_move=False)
        mailbox.dispose(b"7")
        commands = [command[0] for command in mailbox._connection.commands]
        self.assertEqual(commands, ["COPY", "STORE"])
        self.assertTrue(mailbox._needs_expunge)

    def test_delete_flags_message_without_copying(self):
        mailbox = open_mailbox("delete", supports_move=True)
        mailbox.dispose(b"7")
        self.assertEqual(mailbox._connection.commands, [("STORE", b"7", "+FLAGS", r"(\Deleted)")])
        self.assertTrue(mailbox._needs_expunge)

    def test_expunge_runs_on_exit(self):
        mailbox = open_mailbox("delete", supports_move=True)
        mailbox.dispose(b"7")
        connection = mailbox._connection
        mailbox.__exit__(None, None, None)
        self.assertTrue(connection.expunged)


if __name__ == "__main__":
    unittest.main()
