#!/usr/bin/env bash
# Acceptance for #568: the desktop .deb built in Docker for a CI job; a failed build's container kept to inspect.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
# A stand-in `docker` runs the container's commands as a local process, in a copy of ci/ and desktop/, so this runs
# without Docker and without building anything: it checks the script, not the build (desktop-deb.yml builds for real).
#   prove -v tests/acceptance/0568_ci_deb.t      or   bash tests/acceptance/0568_ci_deb.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d)
trap 'pkill -f "$tmp" 2>/dev/null; rm -rf "${tmp:?}"' EXIT
copy="$tmp/repository"
mkdir -p "$copy/ci" "$copy/desktop" "$tmp/bin" "$tmp/state"
cp "$code/ci/build_desktop_deb.sh" "$copy/ci/"
touch "$copy/desktop/Dockerfile"

# The stand-in: `run` starts the container's script with /src as the copy, and with build_deb.sh replaced by
# FAKE_BUILD; the rest answer as Docker would.
cat > "$tmp/bin/docker" <<FAKE
#!/usr/bin/env bash
state="$tmp/state"
case "\$1" in
  build|container) exit 0 ;;
  run)
    shift
    while [ \$# -gt 0 ]; do
      case "\$1" in
        --name) name=\$2; shift 2 ;;
        --volume) source=\${2%%:*}; shift 2 ;;
        --label) shift 2 ;;
        bash) script=\$3; break ;;
        *) shift ;;
      esac
    done
    script=\${script//\/src/\$source}
    script=\${script//desktop\/build_deb.sh/\$FAKE_BUILD}
    ( bash -c "\$script" > "\$state/\$name.log" 2>&1; echo \$? > "\$state/\$name.exit" ) &
    echo \$! > "\$state/\$name.pid"
    echo "\$name" >> "\$state/started" ;;
  logs) cat "\$state/\${!#}.log" 2>/dev/null ;;
  inspect) kill -0 "\$(cat "\$state/\${!#}.pid")" 2>/dev/null && echo true || echo false ;;
  wait) while [ ! -f "\$state/\$2.exit" ]; do sleep 1; done; cat "\$state/\$2.exit" ;;
  rm) echo "\$2" >> "\$state/removed" ;;
esac
FAKE
chmod +x "$tmp/bin/docker"

build() {
    PATH="$tmp/bin:$PATH" GARDEN_DEB_KEEP_MINUTES=1 BUILD_TAG="$1" FAKE_BUILD="$2" \
        timeout 60 "$copy/ci/build_desktop_deb.sh" > "$tmp/$1.out" 2>&1
}

plan 4

build success "mkdir -p desktop/out; touch desktop/out/Garden_0.0.0_amd64.deb"
succeeded=$?
is "$succeeded $(ls "$copy/desktop/out/")" "0 Garden_0.0.0_amd64.deb" \
   "ci/build_desktop_deb.sh builds the image, builds the .deb in a container, and leaves it in desktop/out/"

started=$(date +%s)
build failure "(exit 3)"
failed=$?
took=$(( $(date +%s) - started ))
still_up=$(PATH="$tmp/bin:$PATH" docker inspect --format x garden-deb-failure)
told=$(grep -c "docker exec -it garden-deb-failure bash" "$tmp/failure.out")
is "$failed $([ "$took" -lt 30 ] && echo at-once) $still_up $told" "3 at-once true 1" \
   "A failed build ends the job at once with the build's status, while its container stays up for docker exec, then stays stopped for docker logs and docker cp; the script says how (@hesco, in chat, 2026-12-25 00:01)"

removed=$(cat "$tmp/state/removed" 2>/dev/null | tr '\n' ' ')
pruned=$(grep -c "prune --force --filter label=garden-deb=1 --filter until=24h" "$code/ci/build_desktop_deb.sh")
is "$removed$pruned" "garden-deb-success 1" \
   "A successful build's container is removed; failed ones older than a day are removed at the next build"

handed_back=$(grep -c 'chown -R $builder_uid:$builder_gid desktop/out' "$code/ci/build_desktop_deb.sh")
is "$handed_back" "1" \
   "The files the build makes belong to the user who ran the script, not root"
# By hand, on the CI machine: a real failure (break desktop/build_deb.sh on a branch), then `docker exec -it NAME bash`.
