resource "cloudflare_dns_record" "ses_dkim" {
  for_each = toset(var.ses_dkim_tokens)

  zone_id = data.cloudflare_zone.this.id
  name    = "${each.value}._domainkey.${var.zone_name}"
  type    = "CNAME"
  ttl     = 1
  content = "${each.value}.dkim.amazonses.com"
}

resource "cloudflare_dns_record" "ses_mail_from_mx" {
  zone_id  = data.cloudflare_zone.this.id
  name     = "ses.${var.zone_name}"
  type     = "MX"
  ttl      = 1
  priority = 10
  content  = var.aws_ses_mail_from_mx
}

resource "cloudflare_dns_record" "ses_mail_from_spf" {
  zone_id = data.cloudflare_zone.this.id
  name    = "ses.${var.zone_name}"
  type    = "TXT"
  ttl     = 1
  content = "v=spf1 include:amazonses.com -all"
}
