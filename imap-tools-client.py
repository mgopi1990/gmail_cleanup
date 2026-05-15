from imap_tools import MailBox, AND

# Connect and log in
with MailBox('://gmail.com').login('your_email@gmail.com', 'your_password', 'INBOX') as mailbox:
    
    # Fetch all messages in the inbox
    for msg in mailbox.fetch(AND(all=True)):
        print(f"--- New Email (UID: {msg.uid}) ---")
        
        # 1. Print Standard Headers
        print(f"From: {msg.from_}")
        print(f"To: {msg.to}")
        print(f"Subject: {msg.subject}")
        print(f"Date: {msg.date}")
        
        # 2. Print All Raw Technical Headers (Optional)
        print("\n--- Technical Headers ---")
        for header, values in msg.headers.items():
            print(f"{header}: {values}")
            
        print("\n" + "="*50 + "\n")

