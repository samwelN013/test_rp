
# Actually `two separate SSH arrangements` worth understanding:
- Windows → Ubuntu: `Remote administration` and `VS Code Remote SSH`.
- Ubuntu → GitHub: `Secure authentication when cloning and pulling private repositories`.

<!-- NEXT
1 Branches: How to develop new features without disturbing your stable application.
2 .gitignore: How to prevent API keys, passwords, virtual environments and unnecessary files from entering GitHub.
3 SSH: How to control your Ubuntu machine remotely from Windows.
4 Deployment: How to get your actual trading dashboard running on Ubuntu. -->

# GITHUB fetching, pulling and sychronizing

Step 1 — Ask GitHub for the latest information
Run:
`git fetch origin`

What does this do?
It contacts GitHub and downloads information about new commits without changing your working files.

Think of it as asking GitHub: "Has anything changed since I last checked?"
Step 2 — Inspect the difference
Now execute:
`git status`

If GitHub has a new commit, you should see something like:
`Your branch is behind 'origin/main' by 1 commit`


Step 3 — Retrieve the changes
If it reports that your branch is behind, execute:
`git pull origin main`


Then inspect:
`git status`


Step 4 — Verify the latest commit
Execute:
`git log -3 --oneline`

This displays your three latest commits

# CREATING BRANCHES  -------------------------------

- main: Stable trading dashboard.
- feature/live-market-table: Development of your live market table.
- feature/orderbook: Future order-book integration.
- feature/alerts: Future trading alerts.
You can experiment without immediately changing your stable application.

2. Let's create your first branch
We will create a branch called:
`feature/live-market-table`

This will eventually be where we develop your first live trading webpage table.

Make sure you're still inside:
`C:\trading1\trade_dashboard`


Execute:
`git switch -c feature/live-market-table`


Let's break that down:
- git switch: Changes your current branch.
- -c: Creates a new branch.
- feature/live-market-table: The branch name.
You should see:
Switched to a new branch 'feature/live-market-table'


3. Verify your new branch
Execute:
`git branch`

You should see:
* feature/live-market-table
  main


The asterisk * identifies your currently active branch.

Also execute:
`git status`

Your working tree should still be clean.
4. Learn how to switch between branches
To return to your stable branch:
`git switch main`


To return to your feature branch:
`git switch feature/live-market-table`

Notice that switching branches doesn't delete either branch.

Both remain available.

Your assignment
Execute these commands one at a time:
git switch -c feature/live-market-table

git branch

git status

git switch main

git switch feature/live-market-table

# Make a change on your feature branch
`git switch feature/live-market-table`
`code .`
`git status`
`git diff`
`git add README.md`
`git commit -m "Start live market table feature"`

# Push your feature branch to GitHub
`git branch`
`git push -u origin feature/live-market-table`

<!-- Let's understand this command
Part	               Meaning
git push	            Upload your local commits
-u                     	Set up upstream tracking
origin	                 Your GitHub repository
feature/live-market-table	The branch being uploaded -->

`git push` After this first push, you can normally use just:
`git pull` And to download updates

# Verify it on GitHub
Open your repository:
Open trade_dashboard on GitHubOn GitHub:
1. Find the branch selector, which probably displays main.
2. Click it.
3. Look for feature/live-market-table.
4. Select that branch.
5. Open README.md.

# Phase 7 — Pull Requests and merging              --- happens in github
# Step 7.1 — Create your first Pull Request         --- happens in github
# Step 7.2 — Give the Pull Request a title          --- happens in github

# Step 7.4 — Verify the merge from PowerShell
`git switch main`
`git fetch origin`
`git pull origin main`
`git log --oneline --graph --all`

# Phase 8 — .gitignore and protecting sensitive information

# 8.4 Test whether Git is ignoring the files
Let's test this rather than simply assuming it works.

Open PowerShell and run:
`git check-ignore -v .env`

You should see a result showing that .env is ignored by a rule in .gitignore.
Now test the virtual environment:
`git check-ignore -v .venv/`

And the data folder:
`git check-ignore -v data/`

These commands test the ignore rules even if those folders or files haven't been created yet.

Finally, run:
`git status`