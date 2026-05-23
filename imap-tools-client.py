from imap_tools import MailBox
import os
import re
import sys
import time

DEFAULT_CONFIG_FILE = 'config.txt'
PENDING_FILE = 'pending.txt'
FETCH_STATUS_FILE = 'status.txt'
MAIL_PARENT_FOLDER = 'mails'

def sanitize_folder_name(value):
    if '@' in value and value.count('@') == 1:
        local, domain = value.split('@', 1)
        domain = domain.replace('.', '_')
        value = f"{domain}_at_{local}"
    value = re.sub(r'[^A-Za-z0-9._-]', '_', value)
    return value[:255]


def load_config(config_path):
    config = {}
    with open(config_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if '=' not in line:
                continue
            key, value = line.split('=', 1)
            key = key.strip()
            value = value.strip()
            if (value.startswith("'") and value.endswith("'")) or (value.startswith('"') and value.endswith('"')):
                value = value[1:-1]
            config[key] = value

    missing = []
    for k in ('HOST', 'PORT', 'USER', 'PASSWORD', 'MAIL_FOLDER'):
        if not config.get(k):
            missing.append(k)
    if missing:
        print(f"Missing required config keys: {', '.join(missing)}\nPlease add them to {config_path} or provide a different config file.")
        sys.exit(1)

    try:
        config['PORT'] = int(config['PORT'])
    except ValueError:
        print(f"Invalid PORT in config: {config['PORT']}")
        sys.exit(1)

    return config


def print_usage():
    print('Usage: python3 imap-tools-client.py config.txt <download|delete> [delete_ids_file]')
    print('Examples:')
    print('  python3 imap-tools-client.py')
    print('  python3 imap-tools-client.py config.txt download')
    print('  python3 imap-tools-client.py config.txt delete del_msg_id.txt')
    print('  python3 imap-tools-client.py config.txt listdir')


def save_pending_uid(pending_file, uid):
    if uid is None:
        return
    os.makedirs(os.path.dirname(pending_file), exist_ok=True)
    with open(pending_file, 'w', encoding='utf-8') as pf:
        pf.write(str(uid))


def download_mails(config, mail_folder, pending_file, status_file, last_msg_uid=1):
    batch_size = 25  # Write status after each batch of messages
    processed_count = 0
    sleep_time = 5  # Sleep time in seconds between batches

    criteria = 'ALL' if last_msg_uid <= 1 else f'UID {last_msg_uid + 1}:*'
    if last_msg_uid <= 1:
        print(f"Starting download from the beginning of the mailbox '{mail_folder}'...")
    else:
        print(f"Resuming download from UID {last_msg_uid + 1} in mailbox '{mail_folder}'...")

    os.makedirs(mail_folder, exist_ok=True)

    try:
        with MailBox(config['HOST'], config['PORT']).login(config['USER'], config['PASSWORD'], config['MAIL_FOLDER']) as mailbox:
            total = mailbox.total
            print(f"Total messages to download: {total}")

            last_success_uid = 1
            with open(status_file, 'a', encoding='utf-8') as sf:
                messages = mailbox.fetch(criteria, mark_seen=False, bulk=True)
                for msg in messages:
                    ret_status = process_message(msg, mail_folder)
                    if ret_status != 0:
                        sf.write(f"{msg.uid}: {ret_status}\n")
                    else:
                        last_success_uid = msg.uid

                    processed_count += 1
                    if processed_count % batch_size == 0:
                        print(f"Progress: {processed_count} messages downloaded (last UID: {msg.uid})")
                        save_pending_uid(pending_file, last_success_uid)
                        time.sleep(sleep_time)

            print(f"\nDownload complete. Total messages processed: {processed_count}/{total}")
    except Exception as e:
        print(f"Error connecting or running action: {e}")
        sys.exit(1)


def list_folders(config, subscribed_only=False):
    """List remote mailbox folders and print their names, delimiters and flags."""
    try:
        with MailBox(config['HOST'], config['PORT']).login(config['USER'], config['PASSWORD']) as mailbox:
            folders = mailbox.folder.list('', '*', subscribed_only)
            for f in folders:
                flags = ' '.join(f.flags) if f.flags else '(none)'
                print(f"{f.name}  delim={f.delim}  flags={flags}")
    except Exception as e:
        print(f"Error listing folders: {e}")
        sys.exit(1)


def process_message (msg, mail_folder):
    """Process a batch of messages and save them to disk."""
    try:
        folder = os.path.join(mail_folder, sanitize_folder_name(msg.from_ or 'unknown'))
        os.makedirs(folder, exist_ok=True)

        filename = os.path.join(folder, f'{msg.uid}.txt')
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(f"UID: {msg.uid}\n")
            f.write(f"From: {msg.from_}\n")
            f.write(f"To: {msg.to}\n")
            f.write(f"Cc: {msg.cc or '(none)'}\n")
            f.write(f"Bcc: {msg.bcc or '(none)'}\n")
            f.write(f"Subject: {msg.subject}\n")
            f.write(f"Date: {msg.date}\n\n")

            f.write("--- Headers ---\n")
            for header, values in msg.headers.items():
                f.write(f"{header}: {values}\n")

            f.write("\n--- Body ---\n")
            if msg.text:
                f.write(msg.text)
            elif msg.html:
                f.write(msg.html)
            else:
                f.write("[no body text available]")

            if msg.attachments:
                f.write("\n\n--- Attachments ---\n")
                for attachment in msg.attachments:
                    size_kb = len(attachment.payload) / 1024
                    f.write(f"{attachment.filename}: {size_kb:.2f} KB\n")

        # Save attachments to a UID-named subdirectory
        if msg.attachments:
            attachment_folder = os.path.join(folder, str(msg.uid))
            os.makedirs(attachment_folder, exist_ok=True)
            for attachment in msg.attachments:
                try:
                    att_filename = os.path.join(attachment_folder, attachment.filename or 'unnamed')
                    with open(att_filename, 'wb') as att_file:
                        att_file.write(attachment.payload)
                except Exception as att_err:
                    print(f"Failed to save attachment {attachment.filename} for UID {msg.uid}: {att_err}")
                    return -2

    except Exception as e:
        print(f"Failed to save message {msg.uid}: {e}")
        return -1
    
    return 0  # Success


def delete_mails(config, delete_ids_file):
    if not os.path.exists(delete_ids_file):
        print(f"Delete IDs file '{delete_ids_file}' not found.")
        sys.exit(1)

    with open(delete_ids_file, 'r', encoding='utf-8') as f:
        uids = [line.strip() for line in f if line.strip()]

    if not uids:
        print('No message IDs found to delete.')
        return

    try:
        with MailBox(config['HOST'], config['PORT']).login(config['USER'], config['PASSWORD'], config['MAIL_FOLDER']) as mailbox:
            deleted = []
            for uid in uids:
                try:
                    mailbox.delete(uid)
                    deleted.append(uid)
                except Exception as e:
                    print(f"Failed to delete {uid}: {e}")

            if hasattr(mailbox, 'expunge'):
                try:
                    mailbox.expunge()
                except Exception as e:
                    print(f"Failed to expunge mailbox: {e}")

            print(f"Deleted {len(deleted)} messages.")
    except Exception as e:
        print(f"Error connecting to mailbox: {e}")
        sys.exit(1)


if __name__ == '__main__':
    if len(sys.argv) == 1:
        print_usage()
        sys.exit(0)

    config_path = sys.argv[1]
    if not os.path.exists(config_path):
        print(f"Config file '{config_path}' not found.\nUsage: python3 imap-tools-client.py config.txt <download|delete> [delete_ids_file]")
        sys.exit(1)

    config = load_config(config_path)

    # Validate required keys
    missing = []
    for k in ('HOST', 'PORT', 'USER', 'PASSWORD', 'MAIL_FOLDER'):
        if not config.get(k):
            missing.append(k)
    if missing:
        print(f"Missing required config keys: {', '.join(missing)}")
        sys.exit(1)

    try:
        port = int(config['PORT'])
    except ValueError:
        print(f"Invalid PORT in config: {config['PORT']}")
        sys.exit(1)

    action = sys.argv[2] if len(sys.argv) > 2 else None

    if action == 'download':
        mail_folder = os.path.join(MAIL_PARENT_FOLDER, config['MAIL_FOLDER'])
        pending_file = os.path.join(mail_folder, PENDING_FILE)
        status_file = os.path.join(mail_folder, FETCH_STATUS_FILE)

        last_msg_uid = 1
        if os.path.exists(pending_file):
            with open(pending_file, 'r', encoding='utf-8') as pf:
                content = pf.read().strip()
                if content.isdigit():
                    last_msg_uid = int(content)

        download_mails(config, mail_folder, pending_file, status_file, last_msg_uid)
    elif action == 'listdir':
        # List remote mailbox folders
        list_folders(config)
    elif action == 'delete':
        if len(sys.argv) < 4:
            print('Delete command requires a delete IDs file.')
            print_usage()
            sys.exit(1)
        delete_mails(config, sys.argv[3])
    else:
        print_usage()
        sys.exit(1)

