#!/usr/bin/env bash
# Create a demo Git repository for testing winmerge-py's Git modes.
# RU: Создает demo Git-репозиторий для проверки Git-режимов winmerge-py.

set -euo pipefail

usage() {
    cat <<'USAGE'
Usage: scripts/create_git_demo_repo.sh [--force] [TARGET_DIR]

Creates a Git repository with two diverged branches: master and test.
The final checkout is test, so you can immediately run:

  /path/to/winmerge_py.py --git-ref master
  /path/to/winmerge_py.py --git-branches test master

Default TARGET_DIR: /tmp/winmerge-py-demo-repo

Options:
  --force   remove TARGET_DIR before creating the demo repository
  -h        show this help
USAGE
}

force=0
target_dir="/tmp/winmerge-py-demo-repo"

while [ "$#" -gt 0 ]; do
    case "$1" in
        --force)
            force=1
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            target_dir="$1"
            ;;
    esac
    shift
done

if [ -e "$target_dir" ] && [ "$force" -ne 1 ]; then
    echo "Target already exists: $target_dir" >&2
    echo "Use --force to recreate it." >&2
    exit 1
fi

if [ "$force" -eq 1 ]; then
    case "$target_dir" in
        ""|"."|".."|"/"|"/tmp"|"/home"|"$HOME")
            echo "Refusing to remove unsafe target: $target_dir" >&2
            exit 1
            ;;
    esac
    rm -rf -- "$target_dir"
fi

mkdir -p -- "$target_dir"
cd "$target_dir"

git init -q
git symbolic-ref HEAD refs/heads/master
git config user.name "winmerge-py demo"
git config user.email "winmerge-py-demo@example.invalid"

mkdir -p config docs

cat > README-demo.md <<'EOF'
# Demo repository

This repository is generated for testing winmerge-py Git modes.
Start from branch `test` and compare it with `master`.
EOF

cat > config/app.yaml <<'EOF'
service:
  name: demo
  port: 8080
  log_level: info
EOF

cat > modified-both.txt <<'EOF'
line 1
base value
line 3
EOF

cat > restore-from-master.txt <<'EOF'
base version of a file that existed before branch divergence
EOF

cat > deleted-in-master.txt <<'EOF'
this file existed at the merge base and will be deleted in master
EOF

cat > same.txt <<'EOF'
same on both branches
EOF

git add .
git commit -q -m "base: common files"

git checkout -q -b test

cat > config/app.yaml <<'EOF'
service:
  name: demo
  port: 8081
  log_level: debug
  test_only: true
EOF

cat > modified-both.txt <<'EOF'
line 1
test branch value
line 3
EOF

rm restore-from-master.txt

cat > test-new.txt <<'EOF'
new file created only in test after branch divergence
EOF

mkdir -p docs
cat > docs/test-only.md <<'EOF'
# Test-only document

This file exists only on the test side.
EOF

cat > transient-same-name.txt <<'EOF'
created and deleted in test; master will later create a file with the same name
EOF

git add -A
git commit -q -m "test: modify, delete, and add files"

rm transient-same-name.txt
git add -A
git commit -q -m "test: remove transient file"

git checkout -q master

cat > config/app.yaml <<'EOF'
service:
  name: demo
  port: 9090
  log_level: warn
  master_only: true
EOF

cat > modified-both.txt <<'EOF'
line 1
master branch value
line 3
EOF

cat > restore-from-master.txt <<'EOF'
master version of the base-existing file
EOF

rm deleted-in-master.txt

cat > master-new.txt <<'EOF'
new file created only in master after branch divergence
EOF

mkdir -p docs
cat > docs/master-only.md <<'EOF'
# Master-only document

This file exists only on the master side.
EOF

cat > transient-same-name.txt <<'EOF'
master created this file after test created and deleted a file with the same name
EOF

git add -A
git commit -q -m "master: modify, delete, and add files"

git checkout -q test

cat > untracked-local.txt <<'EOF'
untracked file in the working tree
EOF

cat <<EOF
Demo repository created: $target_dir
Current branch: test

Expected Git directory markers when comparing against master:
  M B  config/app.yaml
  M B  modified-both.txt
  > B  restore-from-master.txt
  < B  deleted-in-master.txt
  > +  master-new.txt
  > +  docs/master-only.md
  < +  test-new.txt
  < +  docs/test-only.md
  > +  transient-same-name.txt
  < +  untracked-local.txt

Try:
  cd "$target_dir"
  /path/to/winmerge_py.py --git-ref master
  /path/to/winmerge_py.py --git-branches test master

In --git-ref master mode, select "restore-from-master.txt" (> B) and press "<"
to test restoring a base-existing file from master into the working tree.
EOF
