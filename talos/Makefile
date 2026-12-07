.ONESHELL:

WORKERS      = $(notdir $(wildcard nodes/workers/*.yaml))
CONTROLPLANE = $(notdir $(wildcard nodes/controlplane/*.yaml))
PATCHES      = $(addprefix --config-patch @, $(wildcard patches/*.yaml))
CP_PATCHES   = $(addprefix --config-patch @, $(wildcard patches/controlplane/*.yaml))
SECRETS_FILE = secrets.yaml
TWO_STEP     = $(patsubst schematics/%-slim.yaml,%,$(wildcard schematics/*-slim.yaml))

CLUSTER_NAME = homelab
API_ENDPOINT = https://ottawa.home.arpa:6443

FACTORY_URL   := https://factory.talos.dev/schematics
TALOS_VERSION := 1.14.7

KUBERNETES_VERSION := 1.36.2

EXTRA_UPGRADE_FLAGS :=
EXTRA_APPLY_FLAGS   :=

empty :=
space := $(empty) $(empty)
comma := ,

.PHONY: config clean

config: config-control config-workers

clean:
	@rm -rf generated

################################################################################

.PHONY: help

help:
	@echo "Usage: make [target]"
	@echo
	@echo "Targets:"
	@echo "  config                  Generate configuration files for all nodes"
	@echo "    config-control          Generate config files for controlplane nodes"
	@echo "    config-workers          Generate config files for worker nodes"
	@echo "  apply                   Apply configuration files to all nodes"
	@echo "    apply-control-<node>    Apply config file to controlplane node"
	@echo "    apply-worker-<node>     Apply config file to worker node"
	@echo "  upgrade                 Upgrade all nodes to desired installer image"
	@echo "    upgrade-control         Upgrade only controlplane nodes"
	@echo "    upgrade-workers         Upgrade only worker nodes"
	@echo "    upgrade-control-<node>  Upgrade a controlplane node"
	@echo "    upgrade-worker-<node>   Upgrade a worker node"
	@echo "  help                    Display this help message"
	@echo "  clean                   Remove generated configuration files"


################################################################################

.PHONY: config-control config-workers

config-control: $(addprefix generated/controlplane/, $(CONTROLPLANE))

config-workers: $(addprefix generated/workers/, $(WORKERS))

generated/workers/%.yaml: nodes/workers/%.yaml $(wildcard patches/*.yaml) Makefile generated/installers/%
	@mkdir -p $(dir $@)
	@echo "Generating config file for worker node $*"
	@talosctl gen config --force --with-secrets $(SECRETS_FILE) \
		--output-types worker $(PATCHES) --config-patch @$< --output $@ \
		--install-image $$(cat generated/installers/$*) \
		--kubernetes-version $(KUBERNETES_VERSION) \
		--talos-version v$(TALOS_VERSION) \
		$(CLUSTER_NAME) $(API_ENDPOINT)

generated/controlplane/%.yaml: nodes/controlplane/%.yaml $(wildcard patches/*.yaml patches/controlplane/*.yaml) Makefile generated/installers/%
	@mkdir -p $(dir $@)
	@echo "Generating config file for controlplane node $*"
	@talosctl gen config --force --with-secrets $(SECRETS_FILE) \
		--output-types controlplane $(PATCHES) $(CP_PATCHES) --config-patch @$< --output $@ \
		--install-image $$(cat generated/installers/$*) \
		--kubernetes-version $(KUBERNETES_VERSION) \
		--talos-version v$(TALOS_VERSION) \
		$(CLUSTER_NAME) $(API_ENDPOINT)

################################################################################

.PHONY: upgrade upgrade-control upgrade-workers upgrade-worker-% upgrade-control-%

upgrade: upgrade-control upgrade-workers

upgrade-control: $(addprefix upgrade-control-, $(basename $(CONTROLPLANE)))

upgrade-control-%: generated/installers/%
	@echo "Upgrading control plane node $*"
	@talosctl upgrade $(EXTRA_UPGRADE_FLAGS) --image $$(cat $<) -n $*

upgrade-workers: $(addprefix upgrade-worker-, $(basename $(WORKERS)))

upgrade-worker-%: generated/installers/%
	@echo "Upgrading worker node $*"
	@talosctl upgrade $(EXTRA_UPGRADE_FLAGS) --image $$(cat $<) -n $*

$(addprefix upgrade-worker-, $(TWO_STEP)): upgrade-worker-%: generated/installers/%-slim generated/installers/%
	@echo "Upgrading worker node $* to slim image"
	@talosctl upgrade $(EXTRA_UPGRADE_FLAGS) --image $$(cat generated/installers/$*-slim) -n $*
	@echo "Upgrading worker node $* to full image"
	@talosctl upgrade $(EXTRA_UPGRADE_FLAGS) --image $$(cat generated/installers/$*) -n $*

################################################################################

.PHONY: apply apply-control-% apply-worker-%

apply: $(addprefix apply-control-, $(basename $(CONTROLPLANE)))
apply: $(addprefix apply-worker-, $(basename $(WORKERS)))

apply-control-%: generated/controlplane/%.yaml
	@echo "Applying config on controlplane node $*"
	@talosctl apply-config $(EXTRA_APPLY_FLAGS) -n $* --file generated/controlplane/$*.yaml

apply-worker-%: generated/workers/%.yaml
	@echo "Applying config on worker node $*"
	@talosctl apply-config $(EXTRA_APPLY_FLAGS) -n $* --file generated/workers/$*.yaml

################################################################################

.PHONY: all-images

all-images: $(addprefix generated/installers/, $(basename $(WORKERS)) $(basename $(CONTROLPLANE)))

.SECONDEXPANSION:

generated/installers/%: $$(firstword $$(wildcard schematics/$$*.yaml) schematics/default.yaml) Makefile
	@mkdir -p $(dir $@)
	@echo "Generating installer ID file for node $*"
	@echo "Using schematic file: $<"
	IMAGE_ID=$$(curl -s --data-binary @$< $(FACTORY_URL) | jq -r '.id')
	echo -n factory.talos.dev/metal-installer/$${IMAGE_ID}:v$(TALOS_VERSION) > $@
