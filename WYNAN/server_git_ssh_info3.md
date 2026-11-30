# ON THE LINUX / UBUNTU PC

# Find your Ubuntu username
In the Ubuntu terminal, execute:
`whoami`
samwelnyanjah

This displays the username of your current Ubuntu account.

# Find the Ubuntu IP address
Execute:
`hostname -I`
192.168.1.13 192.168.1.12 

# Step 4 — Check whether SSH is installed
Execute:
`sudo systemctl status ssh`

There are two possible situations:
SSH installed
You may see:
- Active: active (running)

#  Verify the server identity ON THE WINDOWS PC

Before we configure permanent access, let's verify the fingerprint shown during your first connection.

You're currently inside the Ubuntu SSH session. Execute:
`sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`


It should display a fingerprint similar to:
SHA256:uvOkBzEsPI5FSlqASImfgM5vv4+v9TXAFwKQR8YIqMQ

Compare it with the fingerprint Windows showed you:
SHA256:uvOkBzEsPI5FSlqASImfgM5vv4+v9TXAFwKQR8YIqMQ


They should match exactly. 
This verifies that the host key you accepted belongs to the SSH server on your Ubuntu machine.

# 3. Next: Stop using passwords for SSH login
Currently, every time you connect, SSH asks for your Ubuntu password.

We can improve this using SSH key authentication.
SSH uses two mathematically related keys:

Private key
Keep secret
Stays on your Windows computer. Never share it.

Public key
Safe to share
Installed on Ubuntu so it can recognize your Windows computer.

When you connect, Ubuntu checks whether your Windows computer possesses the matching private key. If authentication succeeds, you can log in without entering your Ubuntu account password each time.

This is widely used when administering remote Linux servers.

# 4. Check whether Windows already has SSH keys
First, return to Windows PowerShell:
`exit`

You should return to a prompt similar to:
PS C:\trading1\trade_dashboard>


Now execute:
`Get-ChildItem "$env:USERPROFILE\.ssh"`

# Generate the keys on Windows
Make sure you're in Windows PowerShell, not inside Ubuntu.
Execute:
`ssh-keygen -t ed25519 -C "windows-to-ubuntu"`

- You'll see something similar to:
- Enter file in which to save the key
- (C:\Users\user/.ssh/id_ed25519):
- Press Enter to accept the default location.

Next:
Enter passphrase (empty for no passphrase):
`913`

# Display your public key
Execute:
`Get-Content "$env:USERPROFILE\.ssh\id_ed25519.pub"`

Install your public key on Ubuntu
Now we need to tell Ubuntu to recognize your Windows computer.
# Copy the public key to Ubuntu

On Windows PowerShell, execute this entire command:
`Get-Content "$env:USERPROFILE\.ssh\id_ed25519.pub" | ssh samwelnyanjah@192.168.1.13 "umask 077; mkdir -p ~/.ssh; cat >> ~/.ssh/authorized_keys; chmod 700 ~/.ssh; chmod 600 ~/.ssh/authorized_keys"`


It may ask:
samwelnyanjah@192.168.1.13's password:
Enter your normal Ubuntu account password.

What does this command do?
Command component	Purpose
Get-Content	Reads your public key from Windows
ssh	Sends it securely to Ubuntu
mkdir -p ~/.ssh	Creates the SSH configuration directory if necessary
authorized_keys	Stores public keys allowed to log in
chmod 700	Restricts access to the SSH directory
chmod 600	Restricts access to the authorized keys file

The important file being created or updated is:
/home/samwelnyanjah/.ssh/authorized_keys

# Test key authentication

Once the first command finishes, run:
`ssh -i "$env:USERPROFILE\.ssh\id_ed25519" samwelnyanjah@192.168.1.13`


You should be asked for your SSH key passphrase, not your Ubuntu account password.
Enter the passphrase you created earlier.

If successful, you'll see:
`samwelnyanjah@HP-ProBook-450-G4:~$`
