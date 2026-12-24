<!-- readme:header-start -->
<!-- ha-marketplace:exclude-start -->
<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=03a9f4&height=200&section=header&text=Cloudflare%20Advanced&fontSize=44&fontColor=ffffff&fontAlignY=40&desc=Homeassistant%20Integration%20to%20interact%20with%20Cloudflare%20Cloud%20with%20advanced%20features%20over...&descAlignY=68&descSize=18" alt="Cloudflare Advanced Banner" width="100%">
</p>
<!-- ha-marketplace:exclude-end -->

# Cloudflare Advanced

<!-- ha-marketplace:exclude-start -->
[![CI](https://github.com/FaserF/ha-cloudflare/actions/workflows/ci.yml/badge.svg)](https://github.com/FaserF/ha-cloudflare/actions/workflows/ci.yml)
[![Downloads (Current release)](https://img.shields.io/github/downloads/FaserF/ha-cloudflare/latest/cloudflare.zip?label=Downloads%20(Current%20release)&style=flat-square)](https://github.com/FaserF/ha-cloudflare/releases)
[![GitHub Release](https://img.shields.io/github/v/release/FaserF/ha-cloudflare?style=flat-square)](https://github.com/FaserF/ha-cloudflare/releases)
[![License](https://img.shields.io/github/license/FaserF/ha-cloudflare.svg?style=flat-square)](LICENSE)
[![Home Assistant Marketplace (fka HACS)](https://img.shields.io/badge/HA-Marketplace-blue.svg?style=flat-square)](https://my.home-assistant.io/redirect/marketplace_repository/?repository=FaserF/ha-cloudflare&category=integration)
[![Add to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=cloudflare)
[![Documentation](https://img.shields.io/badge/docs-Astro_Starlight-blue.svg?style=flat-square)](https://faserf.github.io/ha-cloudflare/)
<!-- ha-marketplace:exclude-end -->

Homeassistant Integration to interact with Cloudflare Cloud with advanced features over official integration

## 🧭 Quick Links

| | | | |
| :--- | :--- | :--- | :--- |
| [📖 Docs](https://faserf.github.io/ha-cloudflare/) | [✨ Features](#-features) | [📦 Installation](#-installation) | [🐛 Issues](https://github.com/FaserF/ha-cloudflare/issues) |
| [🏠 All HA Projects](https://fabiseitz.de/ha) | [🤝 Contributing](#-contributing) | [❤️ Support](#-support-this-project) | [📄 License](#-license) |
<!-- readme:header-end -->

<!-- readme:docs-start -->
## 📖 Website, Live Demo & Documentation

> Explore the website & interactive documentation at **[https://faserf.github.io/ha-cloudflare/](https://faserf.github.io/ha-cloudflare/)** — featuring full-text search, dark/light mode, configuration guides, and FAQ.

[📦 Installation](https://faserf.github.io/ha-cloudflare/installation/) · [⚙️ Configuration](https://faserf.github.io/ha-cloudflare/configuration/) · [🛠️ Troubleshooting](https://faserf.github.io/ha-cloudflare/troubleshooting/) · [🧪 Development](https://faserf.github.io/ha-cloudflare/development/) · [🛡️ Security](https://faserf.github.io/ha-cloudflare/security/) · [📄 Automations](https://faserf.github.io/ha-cloudflare/automations/) · [📄 Services](https://faserf.github.io/ha-cloudflare/services/) · [📄 Support](https://faserf.github.io/ha-cloudflare/support/)
<!-- readme:docs-end -->

<!-- readme:auto-start -->

## 🏗️ Architecture Overview

Homeassistant Integration to interact with Cloudflare Cloud with advanced features over official integration (`v2.0.0`)

- **Type:** `ha-integration`
- **Repository:** `https://github.com/FaserF/ha-cloudflare`
- **HA Domain:** `cloudflare` (`cloud_polling`)
- **Detected CLI Flags:** 3 option(s)

## 📋 Prerequisites

- Home Assistant `2025.1.0+`
- HACS / Home Assistant Marketplace (recommended) or manual copy

## 🚀 Quickstart

1. Install via **Home Assistant Marketplace (fka HACS)** or copy `custom_components/cloudflare` into your HA `/config/custom_components/`.
2. Restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration** and select **Cloudflare Advanced**.

## ⚙️ Configuration

| Key | Scope | Type | Description |
| :--- | :--- | :--- | :--- |
| `auth_type` | `config:user` | `string/auto` | Authentication Method |
| `api_token` | `config:token, options:init` | `string/auto` | API Token |
| `email` | `config:legacy, options:init` | `string/auto` | Email |
| `api_key` | `config:legacy, options:init` | `string/auto` | Global API Key |
| `zones` | `config:select_zones` | `string/auto` | Zones |
| `enable_ddns` | `config:select_zones, options:init` | `string/auto` | Enable DDNS (Select A records in next step) |
| `metrics_url` | `config:select_zones, options:init` | `string/auto` | metrics_url (Optional, e.g. `http://localhost:20241/metrics`) |
| `records` | `config:select_records, options:records` | `string/auto` | DNS Records |
| `privacy_accepted` | `config:privacy` | `string/auto` | I understand and accept this data processing |
| `sentinel_issues_opt_in` | `config:privacy` | `string/auto` | Optional: Share redacted error & diagnostic reports via HA Sentinel |
| `sentinel_analytics_opt_in` | `config:privacy` | `string/auto` | Optional: Share anonymous usage counters via HA Sentinel |
| `update_interval` | `options:init` | `option` | Update Interval (Seconds) |

## 🔌 Services & Endpoints

**Home Assistant Services:** `cloudflare.create_dns_record`, `cloudflare.generate_ssl_certificate`, `cloudflare.migrate_openssl_addon`, `cloudflare.purge_cache`, `cloudflare.update_dns_record`, `cloudflare.update_records`

## 🔗 Automatic FaserF Ecosystem Connectors

| Connector | Protocol | Integration |
| :--- | :--- | :--- |
| **Home Assistant Supervisor / Core** | `native` | Standardized `faserf-ha-templates` / `faserf-addon-sdk` lifecycle & repairs |

## 🛠️ Troubleshooting

- `cannot_connect`: Failed to connect to Cloudflare
- `cannot_connect_metrics`: Failed to connect to cloudflared metrics endpoint
- `invalid_auth`: Invalid authentication
- `invalid_url`: Invalid URL format.
- `no_results`: No matching results found. Please adjust your search.
- `no_zones`: No active zones found in this account
- `privacy_required`: Please confirm the data processing notice to continue.
- `timeout`: Connection timed out. Please try again.
- `unknown`: Unexpected error occurred.

<!-- readme:auto-end -->

<!-- readme:install-start -->
<!-- ha-marketplace:exclude-start -->
## 📦 Installation

### Home Assistant Marketplace (fka HACS) (Recommended)

1. Open **Home Assistant Marketplace** (or **HACS**) in Home Assistant.
2. Search for **ha-cloudflare** (or add `https://github.com/FaserF/ha-cloudflare` as a custom repository).
3. Download the integration and restart Home Assistant.
4. Add the integration via **Settings → Devices & Services → Add Integration** (`cloudflare`).

> 💡 **Browse all FaserF Home Assistant integrations & add-ons:** [https://fabiseitz.de/ha](https://fabiseitz.de/ha)

<!-- ha-marketplace:exclude-end -->
<!-- readme:install-end -->

<!-- readme:support-start -->
## ❤️ Support This Project

> I maintain this project in my **free time** — bug hunting, new features, and testing on real hardware. Every donation helps keep open-source projects independent and 100% free.

<div align="center">

[![GitHub Sponsors](https://img.shields.io/badge/Sponsor%20on-GitHub-%23EA4AAA?style=for-the-badge&logo=github-sponsors&logoColor=white)](https://github.com/sponsors/FaserF)&nbsp;&nbsp;
[![PayPal](https://img.shields.io/badge/Donate%20via-PayPal-%2300457C?style=for-the-badge&logo=paypal&logoColor=white)](https://paypal.me/FaserF)

</div>

More sponsorship options: [https://github.com/sponsors/FaserF](https://github.com/sponsors/FaserF)
<!-- readme:support-end -->

<!-- readme:footer-start -->
## 🤖 Autonomous Agent Commands

Interact with `faserf-hermes-agent[bot]` in issues and pull requests:

- `@faserf-hermes-agent review` — Request an on-demand automated code review.
- `@faserf-hermes-agent resolve` — Request autonomous investigation and bugfix PR generation.
- `@faserf-hermes-agent help` — Display supported commands and capabilities.

## 🤝 Contributing

Contributions, issues, and feature requests are welcome via the [issues page](https://github.com/FaserF/ha-cloudflare/issues).

## 📄 License

Distributed under the [MIT License](LICENSE).
<!-- readme:footer-end -->
