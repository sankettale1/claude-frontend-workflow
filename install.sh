#!/usr/bin/env bash
# Install the /frontend workflow into a project.
#
#   ./install.sh /path/to/project              # add files, never overwrite
#   ./install.sh /path/to/project --force      # also update files that already exist
#   ./install.sh /path/to/project --dry-run    # show what would change; write nothing
#
# An existing .claude/settings.json is never replaced: the hooks are merged into it
# (a backup is written to settings.json.bak first).
# An existing .claude/frontend.config.json is never overwritten.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
target="${1:?usage: ./install.sh /path/to/project [--force] [--dry-run]}"
shift
force=0
dry=0
for arg in "$@"; do
  case "$arg" in
    --force) force=1 ;;
    --dry-run) dry=1 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done
[[ -d "$target" ]] || { echo "No such directory: $target" >&2; exit 1; }
target="$(cd "$target" && pwd)"
dest="$target/.claude"
if [[ $dry == 0 ]]; then
  mkdir -p "$dest/skills" "$dest/agents" "$dest/hooks" "$dest/state"
fi

copy() { # copy <src> <dst>: skip existing unless --force
  local src="$1" dst="$2" label="${2#"$target"/}" verb="added"
  if [[ -e "$dst" ]]; then
    if [[ $force == 0 ]]; then
      echo "  skip (exists)  $label"
      return
    fi
    verb="updated"
  fi
  if [[ $dry == 1 ]]; then
    if [[ $verb == added ]]; then echo "  would add      $label"; else echo "  would update   $label"; fi
    return
  fi
  if [[ -d "$src" ]]; then mkdir -p "$dst" && (cd "$src" && tar --exclude=node_modules -cf - .) | (cd "$dst" && tar -xf -); else cp "$src" "$dst"; fi
  echo "  $verb  $label"
}

echo "Installing into $target$([[ $dry == 1 ]] && echo ' (dry run: nothing will be written)')"
copy "$here/.claude/skills/frontend" "$dest/skills/frontend"
for f in "$here"/.claude/agents/*.md; do copy "$f" "$dest/agents/$(basename "$f")"; done
for f in "$here"/.claude/hooks/*.py; do copy "$f" "$dest/hooks/$(basename "$f")"; done
copy "$here/.claude/state/.gitignore" "$dest/state/.gitignore"

if [[ -e "$dest/settings.json" ]]; then
  if [[ $dry == 1 ]]; then
    echo "  would merge    .claude/settings.json (hook groups added where missing; backup: settings.json.bak)"
  else
    cp "$dest/settings.json" "$dest/settings.json.bak"
    python3 - "$here/.claude/settings.json" "$dest/settings.json" <<'EOF'
import json, sys
ours, theirs_path = json.load(open(sys.argv[1])), sys.argv[2]
theirs = json.load(open(theirs_path))
hooks = theirs.setdefault('hooks', {})
added = 0
for event, groups in ours['hooks'].items():
    existing = {h.get('command') for g in hooks.get(event, []) for h in g.get('hooks', [])}
    for group in groups:
        if not any(h['command'] in existing for h in group['hooks']):
            hooks.setdefault(event, []).append(group)
            added += 1
json.dump(theirs, open(theirs_path, 'w'), indent=2)
print(f'  merged         .claude/settings.json ({added} hook group(s) added, backup: settings.json.bak)')
EOF
  fi
else
  if [[ $dry == 1 ]]; then
    echo "  would add      .claude/settings.json"
  else
    cp "$here/.claude/settings.json" "$dest/settings.json"
    echo "  added          .claude/settings.json"
  fi
fi

if [[ $dry == 0 ]]; then
  chmod +x "$dest"/hooks/*.py "$dest"/skills/frontend/scripts/*
fi

# Print the facts the config holds (used after a real install and by the dry run).
summary() {
  python3 - "$1" <<'EOF'
import json, sys
c = json.load(open(sys.argv[1]))
t, b = c.get('theme') or {}, c.get('build') or {}
print(f"                 stack: {c.get('stack')}   new components: {c.get('newComponents')}   docroot: {c.get('docroot')}")
print(f"                 theme: {t.get('name')} ({t.get('path')})" + (f"   other themes: {', '.join(c['otherThemes'])}" if c.get('otherThemes') else ''))
print(f"                 build: {b.get('command')} (in {b.get('cwd')})   compiled pairs: {len(c.get('compiled', []))}   url: {c.get('localUrl')}")
if c.get('needsTheme'):
    print("   WARNING: no custom theme was found. Set theme.path and reportsDir in")
    print("            .claude/frontend.config.json before running /frontend (it will ask).")
EOF
}

if [[ ! -e "$dest/frontend.config.json" ]]; then
  if [[ $dry == 1 ]]; then
    if detected="$(python3 "$here/.claude/skills/frontend/scripts/detect_project.py" "$target" 2>/dev/null)"; then
      tmp="$(mktemp)"
      printf '%s\n' "$detected" > "$tmp"
      echo "  would detect   .claude/frontend.config.json"
      summary "$tmp"
      rm -f "$tmp"
    else
      echo "  would copy     .claude/frontend.config.json (example; detection failed)"
    fi
  elif python3 "$dest/skills/frontend/scripts/detect_project.py" "$target" --write >/dev/null 2>&1; then
    echo "  detected       .claude/frontend.config.json"
    summary "$dest/frontend.config.json"
    echo "  -> check these values in .claude/frontend.config.json (README step 3)"
  else
    cp "$here/.claude/frontend.config.example.json" "$dest/frontend.config.json"
    echo "  added          .claude/frontend.config.json (example)   <-- edit this for your project (README step 3)"
  fi
else
  echo "  kept           .claude/frontend.config.json (already exists; never overwritten)"
fi

if [[ $dry == 1 ]]; then
  echo "Dry run finished. Nothing was written. Run without --dry-run to install."
else
  echo "Done. Next: review .claude/frontend.config.json, then restart Claude Code in $target."
  echo "Screenshots need Playwright (Node 20+): npm --prefix $target/.claude/skills/frontend/scripts install"
fi
