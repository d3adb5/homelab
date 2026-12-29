locals {
  github_pages_ipv4 = [
    "185.199.108.153",
    "185.199.109.153",
    "185.199.110.153",
    "185.199.111.153",
  ]

  github_pages_ipv6 = [
    "2606:50c0:8000:0:0:0:0:153",
    "2606:50c0:8001:0:0:0:0:153",
    "2606:50c0:8002:0:0:0:0:153",
    "2606:50c0:8003:0:0:0:0:153",
  ]
}

resource "cloudflare_dns_record" "github_pages_ipv4" {
  for_each = toset(local.github_pages_ipv4)
  zone_id  = data.cloudflare_zone.this.id
  name     = var.zone_name
  type     = "A"
  ttl      = 1
  content  = each.key
}

resource "cloudflare_dns_record" "github_pages_ipv4_charts" {
  for_each = toset(local.github_pages_ipv4)
  zone_id  = data.cloudflare_zone.this.id
  name     = "charts.${var.zone_name}"
  type     = "A"
  ttl      = 1
  content  = each.key
}

resource "cloudflare_dns_record" "github_pages_ipv6" {
  for_each = toset(local.github_pages_ipv6)
  zone_id  = data.cloudflare_zone.this.id
  name     = var.zone_name
  type     = "AAAA"
  ttl      = 1
  content  = cidrhost("${each.key}/128", 0)
}

resource "cloudflare_dns_record" "github_pages_ipv6_charts" {
  for_each = toset(local.github_pages_ipv6)
  zone_id  = data.cloudflare_zone.this.id
  name     = "charts.${var.zone_name}"
  type     = "AAAA"
  ttl      = 1
  content  = cidrhost("${each.key}/128", 0)
}

resource "cloudflare_dns_record" "www" {
  zone_id = data.cloudflare_zone.this.id
  name    = "www.${var.zone_name}"
  type    = "CNAME"
  ttl     = 1
  content = data.cloudflare_zone.this.name
}
