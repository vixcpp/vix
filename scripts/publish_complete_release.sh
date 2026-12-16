#!/usr/bin/env bash
# Sign and publish exactly the qualified five-host set. Run only in the
# protected vix-production-release environment with a reviewed deployment.
set -euo pipefail

: "${VIX_RELEASE_TAG:?}"
: "${VIX_SOURCE_SHA:?}"
: "${VIX_RELEASE_TOOL:?}"
: "${VIX_RELEASE_KEY_ID:?}"
: "${VIX_RELEASE_AUTHORITY_PUBLIC_KEY_HEX:?}"
: "${VIX_RELEASE_SIGNING_KEY_HEX:?}"
: "${VIX_OFFICIAL_RELEASE_BASE_URL:?}"
: "${GITHUB_REPOSITORY:?}"

[[ "$VIX_RELEASE_TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
[[ "$VIX_SOURCE_SHA" =~ ^[0-9a-f]{40}$ ]]
[[ "$VIX_RELEASE_KEY_ID" =~ ^[A-Za-z0-9._-]+$ ]]
[[ "$VIX_RELEASE_AUTHORITY_PUBLIC_KEY_HEX" =~ ^[0-9A-Fa-f]{64}$ ]]
test "$VIX_OFFICIAL_RELEASE_BASE_URL" = "https://github.com/$GITHUB_REPOSITORY/releases"
test "$(git rev-parse "$VIX_SOURCE_SHA^{commit}")" = "$VIX_SOURCE_SHA"
version="${VIX_RELEASE_TAG#v}"
test "$version" = "$(git show "$VIX_SOURCE_SHA:CMakeLists.txt" | sed -n 's/^set(_VIX_VERSION_FALLBACK "\([^"]*\)").*/\1/p')"
test -f ".github/release-notes/$VIX_RELEASE_TAG.md"
test -x "$VIX_RELEASE_TOOL"

if [[ "${VIX_REPLACE_INITIAL:-0}" != 1 ]]; then
  if [[ "${VIX_TAGGED_RELEASE_RECOVERY:-0}" == 1 ]]; then
    test "$VIX_RELEASE_TAG" = v3.0.1
    test "$VIX_SOURCE_SHA" = bc804a0c9bdea0f810c4eb67fb7c0a21eb87619c
    test "$GITHUB_REF" = refs/tags/vix-recovery-v3.0.1
    test "$(git rev-parse vix-recovery-v3.0.1^{commit})" = "$GITHUB_SHA"
    test "$(git rev-parse "$VIX_RELEASE_TAG^{commit}")" = "$VIX_SOURCE_SHA"
    test "$(git ls-tree HEAD modules/cli | awk '{print $3}')" = \
      '484e4c92819ad6144dfcc9de8dbafb5b0845359a'
  else
    test "$GITHUB_REF" = "refs/tags/$VIX_RELEASE_TAG"
    test "$GITHUB_SHA" = "$VIX_SOURCE_SHA"
  fi
  if gh release view "$VIX_RELEASE_TAG" --json tagName >/dev/null 2>&1; then
    echo 'A release already exists for this tag; refusing to overwrite it.' >&2
    exit 1
  fi
fi

git submodule status --recursive > "$RUNNER_TEMP/submodules.txt"
! grep -Eq '^[+-U]' "$RUNNER_TEMP/submodules.txt"
qualified_ref="${VIX_QUALIFIED_REF:-refs/tags/$VIX_RELEASE_TAG}"
for archive in candidates/*/*.tar.gz candidates/*/*.zip; do
  gh attestation verify "$archive" --repo "$GITHUB_REPOSITORY" \
    --signer-repo "$GITHUB_REPOSITORY" --source-ref "$qualified_ref" \
    --source-digest "$VIX_SOURCE_SHA"
done
cli_sha="$(git ls-tree "$VIX_SOURCE_SHA" modules/cli | awk '{print $3}')"
[[ "$cli_sha" =~ ^[0-9a-f]{40}$ ]]
test "$(git ls-tree HEAD modules/cli | awk '{print $3}')" = "$cli_sha"
python3 scripts/verify_release_payloads.py \
  --definitions cmake/ReleaseHosts.json --candidates candidates \
  --source-sha "$VIX_SOURCE_SHA" --cli-sha "$cli_sha" \
  --version "$version" --repository "$GITHUB_REPOSITORY"

mkdir -p previous-release release-assets
if [[ "${VIX_REPLACE_INITIAL:-0}" == 1 ]]; then
  test "$VIX_RELEASE_TAG" = 'v3.0.0'
  test "$VIX_SOURCE_SHA" = "${VIX_EXPECTED_SOURCE_SHA:?}"
  old_tag="$(git ls-remote origin "refs/tags/$VIX_RELEASE_TAG^{}" | cut -f1)"
  test "$old_tag" = 'fa7bbb0153c202f32dbd1630473c537d0ac762c8'
  gh release view "$VIX_RELEASE_TAG" --json isDraft,isPrerelease \
    --jq 'if .isDraft or .isPrerelease then error("original release is not stable") else "initial release verified" end'
  gh release download "$VIX_RELEASE_TAG" --dir previous-release
  test "$(find previous-release -maxdepth 1 -type f | wc -l)" = 15
  (cd previous-release && sha256sum --check \
    "$GITHUB_WORKSPACE/.github/release-history/v3.0.0-initial/original-assets.sha256")
  cmp previous-release/release-manifest.toml \
    .github/release-history/v3.0.0-initial/release-manifest.toml
  cmp previous-release/release-signature.toml \
    .github/release-history/v3.0.0-initial/release-signature.toml
else
  previous="$(gh release view --json tagName --jq .tagName)"
  test -n "$previous"
  gh release download "$previous" --dir previous-release \
    --pattern release-manifest.toml --pattern release-signature.toml
fi

sequence="$(python3 scripts/next_release_sequence.py \
  --manifest previous-release/release-manifest.toml \
  --signature previous-release/release-signature.toml \
  --key-id "$VIX_RELEASE_KEY_ID" \
  --public-key "$VIX_RELEASE_AUTHORITY_PUBLIC_KEY_HEX")"
if [[ "${VIX_REPLACE_INITIAL:-0}" == 1 ]]; then test "$sequence" = 193; fi

extra_names=()
if [[ -n "${VIX_LINUX_PUBLIC_NAME:-}" ]]; then
  extra_names+=(--name-override "x86_64-linux-gnu=$VIX_LINUX_PUBLIC_NAME")
fi
python3 scripts/complete_release_catalog.py \
  --definitions cmake/ReleaseHosts.json --candidates candidates \
  --version "$version" --source-sha "$VIX_SOURCE_SHA" \
  --release-tag "$VIX_RELEASE_TAG" --repository "$GITHUB_REPOSITORY" \
  --sequence "$sequence" --assets release-assets \
  --output release-assets/release-spec.toml "${extra_names[@]}"

printf 'format = 1\n\n[[trusted-key]]\nkey-id = "%s"\nalgorithm = "ed25519"\npublic-key = "%s"\n' \
  "$VIX_RELEASE_KEY_ID" "$VIX_RELEASE_AUTHORITY_PUBLIC_KEY_HEX" \
  > "$RUNNER_TEMP/release-trust.toml"
export VIX_RELEASE_TRUST_FILE="$RUNNER_TEMP/release-trust.toml"
(cd release-assets && "$VIX_RELEASE_TOOL" --spec release-spec.toml)
unset VIX_RELEASE_SIGNING_KEY_HEX
(cd release-assets && sha256sum vix-*.tar.gz vix-*.zip \
  release-manifest.toml release-signature.toml > SHA256SUMS)
(cd release-assets && sha256sum --check SHA256SUMS)
test "$(find release-assets -maxdepth 1 -name 'vix-*' -type f | wc -l)" = 5

# The exceptional 3.0.0 replacement is performed only after every candidate
# and the final signed metadata are ready. The original bytes are retained in
# the runner and in the separately verified maintainer recovery copy.
if [[ "${VIX_REPLACE_INITIAL:-0}" == 1 ]]; then
  gh release delete "$VIX_RELEASE_TAG" --yes
  gh api -X DELETE "repos/$GITHUB_REPOSITORY/git/refs/tags/$VIX_RELEASE_TAG"
  tag_object="$(gh api -X POST "repos/$GITHUB_REPOSITORY/git/tags" \
    -f tag="$VIX_RELEASE_TAG" -f message='Corrected complete Vix 3.0.0 release' \
    -f object="$VIX_SOURCE_SHA" -f type=commit --jq .sha)"
  gh api -X POST "repos/$GITHUB_REPOSITORY/git/refs" \
    -f ref="refs/tags/$VIX_RELEASE_TAG" -f sha="$tag_object" >/dev/null
fi

remote_source="$(git ls-remote origin "refs/tags/$VIX_RELEASE_TAG^{}" | cut -f1)"
test "$remote_source" = "$VIX_SOURCE_SHA"
gh release create "$VIX_RELEASE_TAG" --draft --verify-tag --target "$VIX_SOURCE_SHA" \
  --title "Vix $version" --notes-file ".github/release-notes/$VIX_RELEASE_TAG.md" \
  release-assets/vix-*.tar.gz release-assets/vix-*.zip \
  release-assets/release-manifest.toml release-assets/release-signature.toml \
  release-assets/SHA256SUMS

mkdir -p "$RUNNER_TEMP/downloaded-release"
gh release download "$VIX_RELEASE_TAG" --dir "$RUNNER_TEMP/downloaded-release"
test "$(find "$RUNNER_TEMP/downloaded-release" -maxdepth 1 -type f | wc -l)" = 8
for file in release-assets/vix-*.tar.gz release-assets/vix-*.zip \
    release-assets/release-manifest.toml release-assets/release-signature.toml \
    release-assets/SHA256SUMS; do
  cmp "$file" "$RUNNER_TEMP/downloaded-release/$(basename "$file")"
done
(cd "$RUNNER_TEMP/downloaded-release" && sha256sum --check SHA256SUMS)
gh release edit "$VIX_RELEASE_TAG" --draft=false --prerelease=false
gh release view "$VIX_RELEASE_TAG" --json isDraft,isPrerelease,assets \
  --jq 'if (.isDraft or .isPrerelease or (.assets | length) != 8) then error("incomplete public release") else "stable release verified" end'

# Public HTTP downloads are independent of the authenticated draft API path.
mkdir -p "$RUNNER_TEMP/public-downloads"
for file in release-assets/vix-*.tar.gz release-assets/vix-*.zip \
    release-assets/release-manifest.toml release-assets/release-signature.toml \
    release-assets/SHA256SUMS; do
  name="$(basename "$file")"
  curl --fail --location --silent --show-error --retry 3 \
    "https://github.com/$GITHUB_REPOSITORY/releases/download/$VIX_RELEASE_TAG/$name" \
    --output "$RUNNER_TEMP/public-downloads/$name"
  cmp "$file" "$RUNNER_TEMP/public-downloads/$name"
done
(cd "$RUNNER_TEMP/public-downloads" && sha256sum --check SHA256SUMS)
