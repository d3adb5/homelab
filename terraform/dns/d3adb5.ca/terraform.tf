terraform {
  required_version = "~> 1.8"

  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "~> 5.30"
    }
  }
}

provider "cloudflare" {
  api_token = var.api_token
}

data "cloudflare_zone" "this" {
  filter = {
    name = var.zone_name
  }
}

# This is necessary to allow Let's Encrypt to issue certificates.
resource "cloudflare_dns_record" "letsencrypt" {
  zone_id = data.cloudflare_zone.this.id
  name    = var.zone_name
  type    = "CAA"
  ttl     = 1

  data = {
    flags = "128"
    tag   = "issue"
    value = "letsencrypt.org"
  }
}

# Extra CNAME records to create.
resource "cloudflare_dns_record" "extra_cnames" {
  for_each = var.extra_cnames
  zone_id  = data.cloudflare_zone.this.id
  name     = "${each.key}.${var.zone_name}"
  type     = "CNAME"
  ttl      = 1
  content  = each.value
}

# Dynamic DNS record for the homelab.
resource "cloudflare_dns_record" "dynamic" {
  zone_id = data.cloudflare_zone.this.id
  name    = "dyn.${var.zone_name}"
  type    = "A"
  ttl     = 1
  content = "127.0.0.1"

  lifecycle {
    ignore_changes = [content]
  }
}
