#!/bin/sh
# Run only inside the explicitly provisioned, disposable Alpine CI container.
# vix.toml and the common native frontends retain all build/test authority.
set -eu
if [ "$#" -ne 2 ]; then
  echo 'Usage: native_musl_qualification.sh ARCH LITERAL-TEST-FILTER' >&2
  exit 2
fi
architecture=$1
case "$architecture" in
  arm64) architecture=aarch64 ;;
  x86_64|aarch64) ;;
  *) echo 'Unsupported native musl qualification architecture' >&2; exit 2 ;;
esac
case "$2" in
  foundations) patterns='standard:: files:: process:: concurrency:: network::' ;;
  *) patterns=$2 ;;
esac
reference="/src/bootstrap/reference/linux-$architecture-musl-gcc14"
test -f "$reference/reference.json"
mkdir /work
# Authorize only this explicit read-only source mount and its declared Git
# submodules. No wildcard ownership bypass or source repository write.
git config --global --add safe.directory /src
git -C /src submodule foreach --recursive 'git config --global --add safe.directory "$(pwd -P)"'
save_evidence()
{
  status=$?
  trap - EXIT
  if [ -d /work/qualification/evidence ]; then
    cp -R /work/qualification/evidence/. /evidence/ || status=1
  fi
  exit "$status"
}
trap save_evidence EXIT
archive=/work/openssl-3.5.9.tar.gz
curl --fail --location --silent --show-error \
  https://www.openssl.org/source/openssl-3.5.9.tar.gz --output "$archive"
echo "603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a  $archive" | sha256sum --check
mkdir /work/openssl-source
tar -xzf "$archive" -C /work/openssl-source --strip-components=1
vix_provider_jobs=$(python3 -B -c 'import sys; sys.path.insert(0,"/src/scripts"); from native_qualification import resource_check; print(resource_check(2))')
(
  cd /work/openssl-source
  ./config shared no-tests --prefix=/work/openssl-provider --libdir=lib
  make -j"$vix_provider_jobs"
  make install_sw
  cp LICENSE.txt /work/openssl-provider/LICENSE.txt
)
python3 -B /src/scripts/native_qualification.py prepare \
  --repository /src --revision "$(git -C /src rev-parse HEAD)" \
  --reference "$reference" --tool-root system=/usr --tool-root runtime=/lib \
  --openssl /work/openssl-provider --output /work/qualification
for profile in debug release; do
  for pattern in $patterns; do
    python3 -B /src/scripts/native_qualification.py test \
      --directory /work/qualification --pattern "$pattern" --profile "$profile" --jobs 2
  done
done
