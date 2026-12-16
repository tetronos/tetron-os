#!/bin/sh
# Launch, check and remove a TetronOS cloud test VM on Google Compute Engine.
# Usage: scripts/cloud-smoke.sh gce image FILE.raw.tar.gz   bucket + GCE image from `make cloud` output
#        scripts/cloud-smoke.sh gce up                      network, instance with a one-hour mesh invite, wait for the join
#        scripts/cloud-smoke.sh gce check                   tests/cloud-image.py against the VM over its tetron address
#        scripts/cloud-smoke.sh gce status                  what exists and what it costs per hour
#        scripts/cloud-smoke.sh gce down                    delete the VM and the test network, kick the mesh member
# Needs gcloud (logged in, billing on) and, for up/check/down, tetron on this machine as an admin of MESH.
# The image and the bucket are never deleted here. DRY=1 prints the commands and runs nothing that changes state.
# Environment (defaults in brackets):
#   MESH       tetron network name for the join (required for up and down)
#   PROJECT    [gcloud config project]      REGION [us-central1]   ZONE [REGION-a]
#   IMAGE      [newest image of family tetronos-cloud]
#   NAME       [tetronos-cloud-test]        NETWORK [tetronos-test-net]
#   SSH_FROM   CIDR, "auto" (this machine, one lookup at api.ipify.org) or empty [empty]: opens port 22 to it.
#              Empty means no inbound rule at all: the VM is reached over the mesh only.
#   SERIAL=1   enable the serial console [off]       WITH_SA=1  keep the default service account [off: none]
#   MACHINE    [e2-micro]                   DISK_GB [10]
# State and the SSH key go to DO-NOT-COMMIT/work/gce-test/NAME/ (never committed). The invite is never printed or stored.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
[ "${1:-}" = gce ] || { sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
CMD="${2:-}"; ARG="${3:-}"
PROJECT="${PROJECT:-$(gcloud config get-value project 2>/dev/null)}"
REGION="${REGION:-us-central1}"; ZONE="${ZONE:-$REGION-a}"
NAME="${NAME:-tetronos-cloud-test}"; NETWORK="${NETWORK:-tetronos-test-net}"; SUBNET="$NETWORK-sub"
MACHINE="${MACHINE:-e2-micro}"; DISK_GB="${DISK_GB:-10}"; DRY="${DRY:-}"
BUCKET="$PROJECT-images"
WORK="$ROOT/DO-NOT-COMMIT/work/gce-test/$NAME"
[ -n "$PROJECT" ] || { echo "no project: set PROJECT or gcloud config set project" >&2; exit 1; }

say() { printf '%s\n' "$*"; }
# run: print the command in DRY mode, else run it
run() { if [ -n "$DRY" ]; then say "DRY: $*"; else "$@"; fi; }
need_mesh() { [ -n "${MESH:-}" ] || { echo "set MESH to the tetron network name" >&2; exit 1; }; command -v tetron >/dev/null || { echo "tetron is not installed here" >&2; exit 1; }; }
latest_image() { gcloud compute images describe-from-family tetronos-cloud --project="$PROJECT" --format='value(name)'; }
mesh_json() { tetron status --json 2>/dev/null; }
# the member row of this VM: prints "ip endpoint_id" or nothing
member() {
	mesh_json | NAME="$NAME" MESH="$MESH" python3 -c '
import json, os, sys
for n in json.load(sys.stdin).get("networks", []):
    if n.get("network") != os.environ["MESH"]:
        continue
    for m in n.get("peers", []):
        if m.get("hostname") == os.environ["NAME"]:
            print(m.get("ip", ""), m.get("endpoint_id", ""))
            sys.exit(0)'
}
# at least 12 characters of the network key, as tetron kick wants
network_key() {
	mesh_json | MESH="$MESH" python3 -c '
import json, os
for n in json.load(open("/dev/stdin")).get("networks", []):
    if n.get("network") == os.environ["MESH"]:
        print(n["network_key"][:12])
        break'
}

image() {
	[ -f "$ARG" ] || { echo "usage: cloud-smoke.sh gce image FILE.raw.tar.gz" >&2; exit 2; }
	base=$(basename "$ARG" .raw.tar.gz)                      # tetronos-cloud-0.15.0-2-amd64
	img=$(printf '%s' "$base" | tr '.' '-')
	say "bucket gs://$BUCKET, image $img (family tetronos-cloud)"
	run gcloud services enable compute.googleapis.com storage.googleapis.com --project="$PROJECT"
	gcloud storage buckets describe "gs://$BUCKET" --project="$PROJECT" >/dev/null 2>&1 ||
		run gcloud storage buckets create "gs://$BUCKET" --project="$PROJECT" --location="$REGION" --default-storage-class=STANDARD --uniform-bucket-level-access --public-access-prevention
	run gcloud storage cp "$ARG" "gs://$BUCKET/" --project="$PROJECT"
	run gcloud compute images create "$img" --project="$PROJECT" --source-uri="gs://$BUCKET/$(basename "$ARG")" --family=tetronos-cloud --guest-os-features=UEFI_COMPATIBLE --storage-location="$REGION" --description="TetronOS cloud image $base"
}

up() {
	need_mesh
	IMAGE="${IMAGE:-$(latest_image)}"
	say "project $PROJECT, image $IMAGE, $MACHINE in $ZONE, mesh $MESH"
	mkdir -p "$WORK" && chmod 700 "$WORK"
	[ -f "$WORK/key" ] || ssh-keygen -q -t ed25519 -N "" -C "$NAME" -f "$WORK/key"
	gcloud compute networks describe "$NETWORK" --project="$PROJECT" >/dev/null 2>&1 ||
		run gcloud compute networks create "$NETWORK" --project="$PROJECT" --subnet-mode=custom
	gcloud compute networks subnets describe "$SUBNET" --region="$REGION" --project="$PROJECT" >/dev/null 2>&1 ||
		run gcloud compute networks subnets create "$SUBNET" --project="$PROJECT" --network="$NETWORK" --region="$REGION" --range=10.99.0.0/24
	from="${SSH_FROM:-}"
	[ "$from" = auto ] && from="$(curl -s https://api.ipify.org)/32"
	if [ -n "$from" ]; then
		run gcloud compute firewall-rules create "$NAME-ssh" --project="$PROJECT" --network="$NETWORK" --allow=tcp:22 --source-ranges="$from" --target-tags="$NAME"
	else
		say "no inbound rule: the VM is reached over the mesh only"
	fi
	# The invite (single use, one hour) goes into user-data in a file readable only by this user; removed at once.
	ud="$WORK/user-data"
	if [ -n "$DRY" ]; then
		say "DRY: tetron invite $MESH create --expires 1h --json   (key goes into $ud, mode 0600, deleted after instance create)"
	else
		( umask 077
		  inv=$(tetron invite "$MESH" create --expires 1h --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["invite_key"])')
		  { printf '#cloud-config\nusers:\n  - name: tester\n    sudo: ALL=(ALL) NOPASSWD:ALL\n    shell: /bin/bash\n    ssh_authorized_keys:\n      - %s\n' "$(cat "$WORK/key.pub")"
		    printf 'write_files:\n  - path: /etc/tetron/pending-invite\n    permissions: "0600"\n    content: |\n      %s\n' "$inv"; } > "$ud" )
	fi
	sa="--no-service-account --no-scopes"; [ -n "${WITH_SA:-}" ] && sa=""
	meta=""; [ -n "${SERIAL:-}" ] && meta="--metadata=serial-port-enable=TRUE"
	# shellcheck disable=SC2086
	run gcloud compute instances create "$NAME" --project="$PROJECT" --zone="$ZONE" --machine-type="$MACHINE" --image="$IMAGE" --image-project="$PROJECT" \
		--boot-disk-size="${DISK_GB}GB" --boot-disk-type=pd-standard --network="$NETWORK" --subnet="$SUBNET" --tags="$NAME" $sa $meta \
		--metadata-from-file=user-data="$ud"
	[ -n "$DRY" ] || rm -f "$ud"
	[ -n "$DRY" ] && { say "DRY: wait for $NAME in the mesh, then remove the user-data metadata"; return 0; }
	say "waiting for the VM to join $MESH (up to 5 minutes)"
	i=0; row=""
	while [ -z "$row" ]; do
		i=$((i + 1)); [ $i -le 60 ] || { echo "no join after 5 minutes: gcloud compute instances get-serial-port-output $NAME --zone=$ZONE (needs SERIAL=1)" >&2; exit 1; }
		sleep 5; row=$(member || true)
	done
	ip=${row%% *}
	gcloud compute instances remove-metadata "$NAME" --project="$PROJECT" --zone="$ZONE" --keys=user-data >/dev/null
	say "joined as $ip; user-data removed from the metadata"
	say "login: ssh -i $WORK/key -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null tester@$ip"
	say "check: MESH=$MESH scripts/cloud-smoke.sh gce check"
}

check() {
	need_mesh
	row=$(member || true)
	[ -n "$row" ] || { echo "$NAME is not a member of $MESH" >&2; exit 1; }
	exec python3 "$ROOT/tests/cloud-image.py" --host "${row%% *}" --key "$WORK/key" --hostname "$NAME"
}

status() {
	gcloud compute instances list --project="$PROJECT" --filter="name=$NAME" --format='table(name,zone.basename(),machineType.basename(),status,networkInterfaces[0].accessConfigs[0].natIP:label=EXTERNAL_IP)'
	gcloud compute images list --project="$PROJECT" --no-standard-images --format='table(name,family,status,archiveSizeBytes)'
	gcloud compute firewall-rules list --project="$PROJECT" --filter="network~$NETWORK" --format='table(name,sourceRanges.list(),allowed[].map().firewall_rule().list())' 2>/dev/null || true
	say "cost while running: about 0.5 cent/h for the external IP; the e2-micro and a 10 GB standard disk are free tier in us-central1, us-west1 and us-east1 (verify on your bill)"
}

down() {
	need_mesh
	gcloud compute instances describe "$NAME" --project="$PROJECT" --zone="$ZONE" >/dev/null 2>&1 &&
		run gcloud compute instances delete "$NAME" --project="$PROJECT" --zone="$ZONE" --quiet
	gcloud compute firewall-rules describe "$NAME-ssh" --project="$PROJECT" >/dev/null 2>&1 &&
		run gcloud compute firewall-rules delete "$NAME-ssh" --project="$PROJECT" --quiet
	gcloud compute networks subnets describe "$SUBNET" --region="$REGION" --project="$PROJECT" >/dev/null 2>&1 &&
		run gcloud compute networks subnets delete "$SUBNET" --region="$REGION" --project="$PROJECT" --quiet
	gcloud compute networks describe "$NETWORK" --project="$PROJECT" >/dev/null 2>&1 &&
		run gcloud compute networks delete "$NETWORK" --project="$PROJECT" --quiet
	row=$(member || true)
	if [ -n "$row" ]; then
		run tetron kick "$(network_key)" "${row#* }"
	else
		say "$NAME is not a member of $MESH: nothing to kick"
	fi
	say "kept: the GCE image and the bucket"
}

case "$CMD" in
	image) image ;; up) up ;; check) check ;; status) status ;; down) down ;;
	*) echo "usage: cloud-smoke.sh gce image FILE | up | check | status | down" >&2; exit 2 ;;
esac
