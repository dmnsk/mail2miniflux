<p align="center"><img src="assets/logo.svg" width="128" alt="mail2miniflux logo"></p>

# mail2miniflux

Newsletters: the things you signed up for with enthusiasm and now find wedged between two invoices.
This tool moves them from your IMAP mailbox to [Miniflux](https://miniflux.app), where reading is voluntary.
Each sender gets its own feed, with the icon of the sender's website where there is one.
All feeds are collected in the Miniflux category `newsletter`, which is created if it does not exist yet.

Strictly speaking it imports *any* email, including your aunt's holiday photos. She can have a feed too,
but that is probably not what you want. Imported mails are moved to the folder `Processed`,
or deleted for good if you set `after_import = delete`.

You need Python 3.9+, a Miniflux API key and a mailbox for your newsletters.
All mails in that mailbox are imported, so use a dedicated one.

## Status

This is a personal project. My modest Python skills received a jetpack from Claude, who wrote most of the code
while I steered and tested. It is still in the testing phase, and any productive use is **at your own risk**.
Back up your mailbox first, and stay with `after_import = archive` until you trust it. Deleted mails stay deleted.

## Installation

These instructions are tailored to [Uberspace](https://uberspace.de). Other Linux or macOS systems with cron
should work too (Windows will not), but I have not tried them.

On Uberspace 8:

```bash
git clone https://github.com/dmnsk/mail2miniflux.git ~/mail2miniflux
cd ~/mail2miniflux
python3 -m pip install --user .
cp examples/empty.atom ~/www/html/
mkdir -p ~/.config/mail2miniflux
cp examples/config.example.ini ~/.config/mail2miniflux/config.ini
chmod 600 ~/.config/mail2miniflux/config.ini
```

On Uberspace 7, use `python3.14` instead of `python3` and `~/html/` instead of `~/www/html/`.
Elsewhere, put `empty.atom` anywhere Miniflux can fetch it.

`empty.atom` is a feed without entries. Miniflux only creates a feed if it can fetch one from a URL,
so all newsletter feeds point to this file. It contains no personal data.

## Configuration

Edit `~/.config/mail2miniflux/config.ini`:

- `[imap]`: `host`, `username`, `password`
- `[miniflux]`: `url`, `api_key`, `placeholder_feed_url` (public URL of `empty.atom`,
  on Uberspace `https://<username>.uber.space/empty.atom`)

Optional settings are explained in the file itself.

## Usage

Test once:

```bash
~/.local/bin/mail2miniflux -v
```

Then run it every 15 minutes (`crontab -e`):

```cron
*/15 * * * * $HOME/.local/bin/mail2miniflux
```

Confirmation mails (double opt-in) show up in the sender's feed. Open the link there to finish subscribing.

To unsubscribe, use the link in the newsletter. To ignore a sender, check "Do not refresh this feed"
in the feed settings in Miniflux. Their mails are then archived or deleted without being imported.

## Update

```bash
cd ~/mail2miniflux && git pull && python3 -m pip install --user .
```

On Uberspace 7, use `python3.14` here too.

## Tests

The folder `tests` contains automatic checks. They feed the program made-up emails and a pretend Miniflux
and compare the results with what is expected. You do not need them to use mail2miniflux, but they tell you
within a second whether a change has broken something.

Run all checks from the project folder:

```bash
python3 -m unittest
```

If the last line says `OK`, everything works. `FAILED` lists which check found a problem.

MIT License
