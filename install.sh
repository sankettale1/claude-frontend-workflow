#!/usr/bin/env bash
# Install the /frontend workflow into a project.
#
#   ./install.sh /path/to/project              add the files; never overwrite your own files
#   ./install.sh /path/to/project --force      also update the workflow files that already exist
#   ./install.sh /path/to/project --dry-run    show what would change; write nothing
#   ./install.sh /path/to/project --verify     check an installation; write nothing
#
# Never overwritten: .claude/frontend.config.json, reports, the registry and known issues.
# .claude/settings.json is merged (hooks added where missing); the original is kept as
# settings.json.bak, or settings.json.bak-<time> if that already exists.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
target="${1:?usage: ./install.sh /path/to/project [--force] [--dry-run] [--verify]}"
shift
force=0
dry=0
verify=0
for arg in "$@"; do
  case "$arg" in
    --force) force=1 ;;
    --dry-run) dry=1 ;;
    --verify) verify=1 ;;
    *) echo "unknown option: $arg (use --force, --dry-run or --verify)" >&2; exit 2 ;;
  esac
done
[[ -d "$target" ]] || { echo "No such directory: $target. Pass the project root." >&2; exit 1; }
target="$(cd "$target" && pwd)"
dest="$target/.claude"

if [[ $verify == 1 ]]; then
  exec python3 "$here/.claude/skills/frontend/scripts/verify_install.py" "$target"
fi

# Preflight: problems that would stop the install half-way are reported before anything is written.
command -v python3 >/dev/null 2>&1 || {
  echo "python3 is required (3.8 or newer). Install it, then run this again." >&2
  exit 1
}
if [[ -e "$dest/settings.json" ]] && ! python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$dest/settings.json" 2>/dev/null; then
  echo "$dest/settings.json is not valid JSON, so the hooks cannot be merged." >&2
  echo "Fix or move that file, then run the install again. Nothing was written." >&2
  exit 1
fi
if ! command -v git >/dev/null 2>&1; then
  echo "note: git not found. Changed-line scanning needs git (install it for full checks)."
fi
if ! command -v node >/dev/null 2>&1 || [[ "$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)" -lt 20 ]]; then
  if compgen -G "$HOME/.nvm/versions/node/v[2-9][0-9].*/bin/node" >/dev/null; then
    echo "note: the default node is older than 20; screenshots will use the newest nvm Node 20+ (screenshotNode in the config)."
  else
    echo "note: screenshots and runtime checks need Node 20 or newer. Install it, then set screenshotNode in the config."
  fi
fi

if [[ $dry == 0 ]]; then
  mkdir -p "$dest/skills" "$dest/agents" "$dest/hooks" "$dest/state"
fi

copy() { # copy <src> <dst>: skip existing unless --force; never copies bytecode or node_modules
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
  if [[ -d "$src" ]]; then
    mkdir -p "$dst" && (cd "$src" && tar --exclude=node_modules --exclude=__pycache__ --exclude='*.pyc' -cf - .) | (cd "$dst" && tar -xf -)
  else
    cp "$src" "$dst"
  fi
  echo "  $verb  $label"
}

echo "Installing into $target$([[ $dry == 1 ]] && echo ' (dry run: nothing will be written)')"
copy "$here/.claude/skills/frontend" "$dest/skills/frontend"
for f in "$here"/.claude/agents/*.md; do copy "$f" "$dest/agents/$(basename "$f")"; done
for f in "$here"/.claude/hooks/*.py; do copy "$f" "$dest/hooks/$(basename "$f")"; done
copy "$here/.claude/state/.gitignore" "$dest/state/.gitignore"

# Files a newer workflow no longer ships are reported, never deleted: they may be yours.
if [[ $force == 1 && $dry == 0 && -d "$dest/skills/frontend" ]]; then
  python3 - "$here/.claude/skills/frontend" "$dest/skills/frontend" <<'EOF'
import os, sys
src, dst = sys.argv[1], sys.argv[2]
skip = {'node_modules', '__pycache__'}
def files(base):
    out = set()
    for root, dirs, names in os.walk(base):
        dirs[:] = [d for d in dirs if d not in skip]
        for n in names:
            if not n.endswith('.pyc'):
                out.add(os.path.relpath(os.path.join(root, n), base))
    return out
stale = sorted(files(dst) - files(src))
if stale:
    print('  stale (no longer shipped, not removed; delete by hand if unused):')
    for p in stale:
        print('       .claude/skills/frontend/' + p)
EOF
fi

if [[ -e "$dest/settings.json" ]]; then
  if [[ $dry == 1 ]]; then
    echo "  would merge    .claude/settings.json (hook groups added where missing; original kept)"
  else
    python3 - "$here/.claude/settings.json" "$dest/settings.json" <<'EOF'
import json, os, shutil, sys, time
ours = json.load(open(sys.argv[1]))
path = sys.argv[2]
theirs = json.load(open(path))
hooks = theirs.setdefault('hooks', {})
added = 0
for event, groups in ours['hooks'].items():
    existing = {h.get('command') for g in hooks.get(event, []) for h in g.get('hooks', [])}
    for group in groups:
        if not any(h['command'] in existing for h in group['hooks']):
            hooks.setdefault(event, []).append(group)
            added += 1
if added == 0:
    print('  unchanged      .claude/settings.json (all workflow hooks already present)')
else:
    backup = path + '.bak'
    if os.path.exists(backup):
        backup = path + '.bak-' + time.strftime('%Y%m%d-%H%M%S')
    shutil.copy2(path, backup)
    json.dump(theirs, open(path, 'w'), indent=2)
    print(f'  merged         .claude/settings.json ({added} hook group(s) added; original kept as {os.path.basename(backup)})')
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
  chmod +x "$dest"/hooks/*.py "$dest"/skills/frontend/scripts/*.py "$dest"/skills/frontend/scripts/*.mjs 2>/dev/null || true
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
if not c.get('localUrl'):
    print("   NOTE: localUrl is empty. Set it to your site URL (for DDEV: `ddev describe`), or test nodes and checks cannot run.")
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
    echo "  -> check these values in .claude/frontend.config.json (README: Check the settings)"
  else
    cp "$here/.claude/frontend.config.example.json" "$dest/frontend.config.json"
    echo "  added          .claude/frontend.config.json (example)   <-- edit this for your project (README: Check the settings)"
  fi
else
  echo "  kept           .claude/frontend.config.json (already exists; never overwritten)"
fi

if [[ $dry == 1 ]]; then
  echo "Dry run finished. Nothing was written. Run without --dry-run to install."
else
  echo "Done. Check it with: ./install.sh $target --verify"
  echo "Next: review .claude/frontend.config.json, then restart Claude Code in $target."
  echo "Screenshots need Playwright (Node 20+): npm --prefix $target/.claude/skills/frontend/scripts install"
fi
