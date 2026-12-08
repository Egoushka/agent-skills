#!/usr/bin/env bash
# Clean-install check: takes the latest published release of agent-skills as a stranger would (fresh HOME,
# empty folder, bare PATH, nothing from this checkout), installs every skill with the `skills` CLI the way the
# README says, and proves each one landed in the agent's skills folder. Also checks that every skill in the
# release has the frontmatter an agent needs and that the README catalog and install lines name real skills.
# A missing release is a failure, never a skip. Optional: GH_TOKEN lifts the GitHub API rate limit.
set -euo pipefail

repo=Egoushka/agent-skills
name=agent-skills

if [[ -z "${OUTSIDER_CLEAN:-}" ]]; then
  self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
  work=$(mktemp -d)
  mkdir -p "$work/home" "$work/cwd" "$work/tmp"
  cd "$work/cwd"
  exec env -i HOME="$work/home" TMPDIR="$work/tmp" PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin \
    OUTSIDER_CLEAN=1 OUTSIDER_WORK="$work" ${GH_TOKEN:+GH_TOKEN="$GH_TOKEN"} bash "$self"
fi
trap 'rm -rf "$OUTSIDER_WORK"' EXIT

step() { printf '\n== %s\n' "$*"; }
die() { printf 'OUTSIDER-FAIL: %s\n' "$*" >&2; exit 1; }
command -v curl >/dev/null || die "curl is not on the bare PATH"
command -v tar >/dev/null || die "tar is not on the bare PATH"
command -v npx >/dev/null || die "npx is not on the bare PATH: the README installs with 'npx skills add'"

step "latest release of $repo"
auth=(); [[ -n "${GH_TOKEN:-}" ]] && auth=(-H "Authorization: Bearer $GH_TOKEN")
api=$(curl -sS ${auth[@]+"${auth[@]}"} -w '\n%{http_code}' "https://api.github.com/repos/$repo/releases/latest") || die "cannot reach api.github.com"
code=${api##*$'\n'}; body=${api%$'\n'*}
case "$code" in
  200) ;;
  404) die "$repo has no published release yet: nothing a stranger could install" ;;
  403|429) die "GitHub API rate limit (HTTP $code); set GH_TOKEN and run again" ;;
  *) die "release lookup answered HTTP $code" ;;
esac
tag=$(sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p' <<<"$body" | head -n 1)
[[ -n "$tag" ]] || die "the release answer has no tag_name"
echo "latest: $tag"

step "download the release archive"
mkdir -p "$HOME/src"
curl -fsSL "https://github.com/$repo/archive/refs/tags/$tag.tar.gz" -o "$HOME/archive.tar.gz" || die "cannot download the archive of $tag"
tar -xzf "$HOME/archive.tar.gz" -C "$HOME/src" --strip-components=1
cd "$HOME/src"

# Value of a key in the first frontmatter block of a SKILL.md; a folded value starts on the next, indented line.
front() {
  awk -v k="$1" 'NR==1&&$0!="---"{exit} NR>1&&$0=="---"{exit}
    f&&/^[ \t]+[^ \t]/{sub(/^[ \t]+/,"");print;exit} f{exit}
    index($0,k":")==1{v=$0;sub("^"k": *","",v);gsub(/^["\047]|["\047]$/,"",v);if(v!=""){print v;exit}f=1}' "$2"
}

step "every skill has a SKILL.md an agent can load"
names=""
for dir in skills/*/; do
  skill=$(basename "$dir")
  file="skills/$skill/SKILL.md"
  [[ -f "$file" ]] || die "$skill: no SKILL.md"
  [[ "$(front name "$file")" == "$skill" ]] || die "$skill: frontmatter name is '$(front name "$file")', not the folder name"
  [[ -n "$(front description "$file")" ]] || die "$skill: frontmatter has no description"
  names="$names $skill"
done
count=$(wc -w <<<"$names" | tr -d ' ')
[[ "$count" -gt 0 ]] || die "the release has no skills"
echo "$count skills"

step "README catalog links and install lines name real skills"
for link in $(grep -o '(skills/[A-Za-z0-9._-]*)' README.md | tr -d '()' | sort -u); do
  [[ -f "$link/SKILL.md" ]] || die "README links $link, which is not a skill in the release"
done
grep -q "npx skills add $repo" README.md || die "README has no 'npx skills add $repo' install line"
for skill in $(grep "npx skills add $repo" README.md | sed -n "s/.* -s \([A-Za-z0-9._-]*\).*/\1/p"); do
  grep -qw -- "$skill" <<<"$names" || die "README installs '$skill', which the release does not have"
  echo "ok   $skill"
done

step "install every skill with the skills CLI"
npx -y skills add "$HOME/src" -g -a claude-code -s '*' -y </dev/null >"$HOME/install.log" 2>&1 || { tail -n 20 "$HOME/install.log"; die "npx skills add failed"; }
for skill in $names; do
  [[ -f "$HOME/.claude/skills/$skill/SKILL.md" ]] || die "$skill did not land in ~/.claude/skills"
done
echo "$count skills installed into ~/.claude/skills"

echo
echo "OUTSIDER-OK: $name $tag: $count skills installable from the published release"
