# MASTERING -- GIT-- and -- github --

# -- CONFIGURE GIT ----
## Step 1. Verify your Git configuration
On your `Windows PC`, open `PowerShell` or the` VS Code terminal.`

Run these commands individually:
`git --version`
git version 2.52.0.windows.1

Then:
`git config --global user.name`
samwelN013

And:
`git config --global user.email`
nyernjahsirmwel@gmail.com


The first command should return a Git version. The other two should return the name and email associated with your Git commits.

If the name or email is missing, configure them:
`git config --global user.name "Your GitHub Name"`
`git config --global user.email "Your GitHub Email"`


Use the email associated with your GitHub account.

Important: `Git identity and GitHub authentication are two different things`. Configuring your name and email does not log you into GitHub.

# CONFIGURE -- GITHUB --

On PowerShell, run:
`git credential-manager --version`
2.6.1+786ab03440ddc82e807a97c0e540f5247e44cec6

Then:
`git config --global --get credential.helper`
nothing returned so far

In PowerShell, execute:
`git config --global credential.helper manager`

This tells Git to use Git Credential Manager whenever authentication is required.

## Then:
`git config --global --get credential.helper`
manager

# Step 3 — Create your development workspace

Let's establish a permanent location for your trading projects.

In PowerShell, execute:
`mkdir C:\Trading`

Then:
`cd C:\Trading`

Check your current location:
`pwd`

You should see:
Path
----
C:\Trading

# CREATED A REPO on github website and yet to clone it
Our repository:
- Name: trade_dashboard
- GitHub username: samwelN013
- Visibility: Private
- URL: https://github.com/samwelN013/trade_dashboard.git

## Cloning your repository
Step 1. What does cloning mean?
When you created trade_dashboard on GitHub, you created an online repository.

But your Windows computer doesn't automatically have its files.

Cloning means downloading a complete copy of a GitHub repository onto your local computer, including its Git history.

Think of it as bringing your online project into your development workspace.

Step 2. Clone the repository
You are currently here:
PS C:\trading1>


Perfect. Don't change directories.

Execute:
`git clone https://github.com/samwelN013/trade_dashboard.git`

--- cloning initiates the git into the cloned folder ---


Because this is your first authenticated GitHub operation, Git Credential Manager may open a browser asking you to sign in.
- Sign in to GitHub.
- Authorize Git Credential Manager if prompted.
- Return to PowerShell.
You should see something resembling:
Cloning into 'trade_dashboard'...
remote: Enumerating objects...
Receiving objects: 100%


Step 3. Enter the cloned repository
Execute:
`cd trade_dashboard`

Then:
`pwd`


Expected location:`
`C:\trading1\trade_dashboard`


Step 4. Inspect your repository
Execute:
`dir`


You should see your README.md file.

Now execute:
`git status`


Ideally, you should see:
On branch main
Your branch is up to date with 'origin/main'.

nothing to commit, working tree clean


Don't worry if some wording differs slightly.
Step 5. Understand what just happened
Three important concepts:
Term	Meaning
Local repository	Your copy on Windows
Remote repository	Your copy on GitHub
origin	Git's default nickname for the remote repository

Let's verify the remote connection:
`git remote -v`


Expected output:
`origin  https://github.com/samwelN013/trade_dashboard.git (fetch)`
`origin  https://github.com/samwelN013/trade_dashboard.git (push)`


This confirms that your local project knows where its GitHub repository lives.

# SHOW contents of the folder even with hidden files like `.git`
You can verify this in PowerShell:
`Get-ChildItem -Force`

The -Force option displays hidden files and folders. <ie>
<!-- Mode                 LastWriteTime         Length Name
----                 -------------         ------ ----
d--h--        11/27/2026   9:53 AM                .git
-a----        11/27/2026   9:52 AM             85 README.md -->

# Initiate VSCODE . through the powershell Terminal
Powershell
` code .`

The dot (.) means the current directory.
VS Code should open your trade_dashboard project.

# Step 3. Check what Git has detected
Return to PowerShell and execute:
`git status`
You should see that README.md has been modified.

Then execute:
`git diff`
This command shows precisely what changed compared with your last commit.

----------------------------------
Remember the : at the bottom of your previous output? That's the pager waiting for your input.
How to exit
Simply press:
`q`


That's it! You'll return to:
PS C:\trading1\trade_dashboard>


A useful tip
When using Git:
Command	Purpose
`q	Exit the output viewer`
`Space	Move one page down`
`b	Move one page up`
`Enter	Move one line down`
`/word	Search for a word`

One additional trick
If you prefer Git to display output directly in PowerShell without opening the pager, you can use:
`git --no-pager diff`

# GIT NEcessary  commnds

`git add README.md`  =  stages that particular file for commiting
`git add .`  = stages all edited files for commiting

`git status`  = reveals the staging status

`git commit -m "Update project README"`   = commits the file to git

`git status`

`git push origin main`   = pushes it to the main git branch

# But before we experiment, let's understand the underlying commands.
- `git fetch `downloads information about new remote commits without integrating them into your current branch.
- `git merge` integrates changes from another branch.

- `git pull` normally performs a `fetch` followed by an `integration (merge or rebase, depending on configuration)`.

# Our Git command reference so far
Keep this table. We'll gradually build your personal Git reference guide.

# Command	What it does
`git clone`	Download a repository
`git status`	Inspect repository state
`git diff`	Inspect unstaged changes
`git add .`	Stage changes
`git commit -m "message"`	Record changes
`git push	`Upload commits
`git pull`	Retrieve and integrate remote changes
`git remote -v`	Inspect remote connections