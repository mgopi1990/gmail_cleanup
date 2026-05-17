imap-tools-client

Install

```bash
mkdir mail_cleanup/
cd mail_cleanup
virtualenv .venv
. .venv/bin/activate

python -m pip install --upgrade pip
pip install imap-tools
```

Usage

- Fill `config.txt` with IMAP parameters or provide a custom config file as the first argument.

Example `config.txt` format:
Please refer `config_template.txt` for reference

HOST='imap.gmail.com'
PORT='993'
USER='your_email@gmail.com'
PASSWORD='your_app_password'
MAIL_FOLDER='INBOX'

Run:

```bash
## prints help and exit
python3 imap-tools-client.py

## loads config.txt and downloads
python3 imap-tools-client.py config.txt download

## deletes msg id from the del_msg_id list
python3 imap-tools-client.py config.txt delete del_msg_id.txt
```

Notes

- For Gmail accounts, generate an App Password (requires 2-Step Verification) and use it as `PASSWORD`.
- The script saves each message under `mails/MAIL_FOLDER/<sanitized-from-address>/<uid>.txt` and includes headers and body.
