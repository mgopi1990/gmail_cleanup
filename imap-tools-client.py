from imap_tools import MailBox, AND
import os
import re
import sys

DEFAULT_CONFIG_FILE = 'config.txt'


def sanitize_folder_name(value):
    value = value.replace('@', '_at_')
    value = re.sub(r'[^A-Za-z0-9._-]', '_', value)
    return value[:255]


def load_config(path):
    config = {}
    with open(path, 'r', encoding='utf-8') as f:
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
        port = int(config['PORT'])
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


def download_mails(config):
    mail_folder = config['MAIL_FOLDER']
    pending_file = os.path.join('mails', sanitize_folder_name(mail_folder), 'pending.txt')
    last_msg_uid = None
    batch_size = 50  # Process 50 messages at a time
    processed_count = 0
    
    try:
        with MailBox(config['HOST'], config['PORT']).login(config['USER'], config['PASSWORD'], mail_folder) as mailbox:
            total = mailbox.total  # Get total message count
            print(f"Total messages to download: {total}")
            
            # Fetch all messages with pagination using bulk=True for optimized performance
            messages = mailbox.fetch(AND(all=True), mark_seen=False, bulk=True)
            batch = []
            
            for msg in messages:
                batch.append(msg)
                
                # Process batch when it reaches batch_size
                if len(batch) >= batch_size:
                    _process_message_batch(batch, mail_folder, pending_file)
                    processed_count += len(batch)
                    last_msg_uid = batch[-1].uid
                    print(f"Progress: {processed_count}/{total} messages downloaded (Last UID: {last_msg_uid})")
                    batch = []
            
            # Process remaining messages in final batch
            if batch:
                _process_message_batch(batch, mail_folder, pending_file)
                processed_count += len(batch)
                last_msg_uid = batch[-1].uid
                print(f"Progress: {processed_count}/{total} messages downloaded (Last UID: {last_msg_uid})")

        print(f"\nDownload complete. Total messages processed: {processed_count}")
        
    except Exception as e:
        print(f"Error connecting or running action: {e}")
        if last_msg_uid:
            print(f"Last processed message UID: {last_msg_uid}")
            os.makedirs(os.path.dirname(pending_file), exist_ok=True)
            with open(pending_file, 'w', encoding='utf-8') as pf:
                pf.write(str(last_msg_uid))
            print(f"Progress saved to {pending_file}")

        sys.exit(1)


def _process_message_batch(batch, mail_folder, pending_file):
    """Process a batch of messages and save them to disk."""
    for msg in batch:
        try:
            folder = os.path.join('mails', sanitize_folder_name(mail_folder), sanitize_folder_name(msg.from_ or 'unknown'))
            os.makedirs(folder, exist_ok=True)

            filename = os.path.join(folder, f'{msg.uid}.txt')
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(f"UID: {msg.uid}\n")
                f.write(f"From: {msg.from_}\n")
                f.write(f"To: {msg.to}\n")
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

            # Save progress after each message within the batch
            os.makedirs(os.path.dirname(pending_file), exist_ok=True)
            with open(pending_file, 'w', encoding='utf-8') as pf:
                pf.write(str(msg.uid))
                
        except Exception as e:
            print(f"Failed to save message {msg.uid}: {e}")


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
        download_mails(config)
    elif action == 'delete':
        if len(sys.argv) < 4:
            print('Delete command requires a delete IDs file.')
            print_usage()
            sys.exit(1)
        delete_mails(config, sys.argv[3])
    else:
        print_usage()
        sys.exit(1)

