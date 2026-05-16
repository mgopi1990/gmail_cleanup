from imap_tools import MailBox, AND
import os
import re

def sanitize_folder_name(value):
    value = value.replace('@', '_at_')
    value = re.sub(r'[^A-Za-z0-9._-]', '_', value)
    return value[:255]

# Connect and log in
with MailBox('imap.gmail.com', 993).login('your_email@gmail.com', 'your_password', 'INBOX') as mailbox:
    
    # Fetch all messages in the inbox
    for msg in mailbox.fetch(AND(all=True)):
        folder = os.path.join('mails', sanitize_folder_name(msg.from_ or 'unknown'))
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

        print(f"Saved {filename}")