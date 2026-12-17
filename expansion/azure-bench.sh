#!/usr/bin/env bash
# Muse-operated Azure TwinCAT bench. Run by Muse from its Linux VM.
# Auth: service principal via environment (injected from secure vault):
#   AZURE_TENANT_ID AZURE_CLIENT_ID AZURE_CLIENT_SECRET AZURE_SUBSCRIPTION_ID
# Prerequisite: Viswa creates resource group $RG once in the portal and
# scopes the service principal to that group only. A principal scoped to
# one resource group cannot create that group, so `provision` does not try.
set -euo pipefail
RG="${RG:-twincat-bench-rg}"
LOC="${LOC:-westus2}"
VM="${VM:-twincat-bench}"
SIZE="${SIZE:-Standard_B2ms}"
# Auto-shutdown is a backstop only (Muse deallocates after each session).
# Time is UTC in the Azure CLI: 1000 UTC = 02:00 PST / 03:00 PDT, after
# Viswa's late-evening work window, never during it.
AUTO_SHUTDOWN_UTC="${AUTO_SHUTDOWN_UTC:-1000}"

login() {
  : "${AZURE_TENANT_ID:?missing}" "${AZURE_CLIENT_ID:?missing}"
  : "${AZURE_CLIENT_SECRET:?missing}" "${AZURE_SUBSCRIPTION_ID:?missing}"
  az login --service-principal -t "$AZURE_TENANT_ID" -u "$AZURE_CLIENT_ID" \
    -p "$AZURE_CLIENT_SECRET" --output none
  az account set --subscription "$AZURE_SUBSCRIPTION_ID" --output none
}

vm_state() {
  az vm get-instance-view -g "$RG" -n "$VM" \
    --query "instanceView.statuses[?starts_with(code,'PowerState/')].displayStatus | [0]" -o tsv
}

lock_down_nsg() {
  # az vm create's default NSG allows RDP (3389) from the internet.
  # Remove that and every other default allow, then permit only Tailscale's
  # UDP port. SSH and ADS are reachable only over the Tailscale network.
  local nsg
  nsg="$(az network nsg list -g "$RG" --query "[0].name" -o tsv)"
  [ -n "$nsg" ] || { echo "no NSG found in $RG" >&2; exit 1; }
  for rule in $(az network nsg rule list -g "$RG" --nsg-name "$nsg" \
      --query "[?access=='Allow' && direction=='Inbound'].name" -o tsv); do
    az network nsg rule delete -g "$RG" --nsg-name "$nsg" -n "$rule" --output none
  done
  az network nsg rule create -g "$RG" --nsg-name "$nsg" -n allow-tailscale \
    --priority 100 --direction Inbound --access Allow --protocol Udp \
    --destination-port-ranges 41641 --source-address-prefixes Internet \
    --output none
  echo "NSG $nsg locked down: inbound UDP 41641 (Tailscale) only"
}

case "${1:-status}" in
  provision)
    login
    az group show -n "$RG" --output none 2>/dev/null || {
      echo "resource group $RG does not exist; Viswa creates it once and" >&2
      echo "scopes the service principal to it, then re-run provision" >&2
      exit 1
    }
    if az vm show -g "$RG" -n "$VM" --output none 2>/dev/null; then
      echo "VM $VM already exists, not recreating; state: $(vm_state)"
    else
      # Windows needs an admin password even though access is SSH-key and
      # Tailscale only; generate one and never print it. It is recoverable
      # via Azure password reset if ever needed.
      ADMIN_PW="Bench!$(openssl rand -hex 16)"
      az vm create -g "$RG" -n "$VM" \
        --image MicrosoftWindowsServer:WindowsServer:2025-datacenter-azure-edition:latest \
        --size "$SIZE" --os-disk-size-gb 128 --storage-sku StandardSSD_LRS \
        --admin-username benchadmin --admin-password "$ADMIN_PW" \
        --public-ip-sku Standard --output none
      unset ADMIN_PW
    fi
    lock_down_nsg
    az vm auto-shutdown -g "$RG" -n "$VM" --time "$AUTO_SHUTDOWN_UTC" --output none
    echo "provisioned $VM ($SIZE) in $LOC; auto-shutdown backstop ${AUTO_SHUTDOWN_UTC} UTC"
    echo "next: bootstrap over Run Command (OpenSSH, Tailscale, Git, Python, Cursor)"
    ;;
  start) login; az vm start -g "$RG" -n "$VM" --output none; echo "started: $(vm_state)" ;;
  deallocate)
    login
    az vm deallocate -g "$RG" -n "$VM" --output none
    state="$(vm_state)"
    echo "state after deallocate: $state"
    [ "$state" = "VM deallocated" ] || { echo "WARNING: not deallocated, compute may still bill" >&2; exit 1; }
    ;;
  status) login; vm_state ;;
  snapshot)
    login
    state="$(vm_state)"
    [ "$state" = "VM deallocated" ] || {
      echo "snapshot needs a deallocated VM for a consistent disk (now: $state)" >&2; exit 1; }
    az snapshot create -g "$RG" -n "$VM-golden-$(date +%Y%m%d)" \
      --source "$(az vm show -g "$RG" -n "$VM" --query storageProfile.osDisk.managedDisk.id -o tsv)" \
      --output none
    echo snapshot-created
    ;;
  run)
    login; shift
    [ "$#" -ge 1 ] || { echo "usage: $0 run '<powershell>'" >&2; exit 2; }
    az vm run-command invoke -g "$RG" -n "$VM" \
      --command-id RunPowerShellScript --scripts "$1" \
      --query "value[0].message" -o tsv
    ;;
  *) echo "usage: $0 provision|start|deallocate|status|snapshot|run '<powershell>'" >&2; exit 2 ;;
esac
