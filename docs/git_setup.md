# Git / GitHub setup
```bash
git init -b main
git add .
git status            # confirm .env, data/raw, data/processed, models/ and *.db are NOT listed
git commit -m "Cricket Intelligence AI: ML core, API, frontend, deployment"
git remote add origin https://github.com/<you>/cricket-intelligence-ai.git
git push -u origin main
```
Suggested history if you want per-phase commits: commit after each phase's files are in place
(ML core -> backend -> frontend -> deployment/docs).
If a secret is ever committed: rotate it immediately (a git revert does not remove it from history).
