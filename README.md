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
## 📖 Documentation & Guides

> Browse the interactive documentation UI at **[https://faserf.github.io/ha-cloudflare/](https://faserf.github.io/ha-cloudflare/)** — featuring full-text search, dark/light mode, configuration guides, and FAQ.

[📦 Installation](https://faserf.github.io/ha-cloudflare/installation/) · [⚙️ Configuration](https://faserf.github.io/ha-cloudflare/configuration/) · [🛠️ Troubleshooting](https://faserf.github.io/ha-cloudflare/troubleshooting/) · [🧪 Development](https://faserf.github.io/ha-cloudflare/development/) · [🛡️ Security](https://faserf.github.io/ha-cloudflare/security/) · [📄 Automations](https://faserf.github.io/ha-cloudflare/automations/) · [📄 Services](https://faserf.github.io/ha-cloudflare/services/) · [📄 Support](https://faserf.github.io/ha-cloudflare/support/)
<!-- readme:docs-end -->

<!-- readme:custom-start -->
[![Downloads (Current release)](https://img.shields.io/github/downloads/FaserF/ha-cloudflare/latest/cloudflare.zip?label=Downloads%20(Current%20release)&style=flat-square)](https://github.com/FaserF/ha-cloudflare/releases)
<!-- ha-marketplace:exclude-end -->

A secure, production-ready Home Assistant integration for Cloudflare. Monitor zone analytics, manage Zero Trust tunnels, control page rules, secure apps, and modify DNS records directly from Home Assistant.

## 🧭 Quick Links

| | | | |
| :--- | :--- | :--- | :--- |
| [📖 Documentation Site](https://faserf.github.io/ha-cloudflare/) | [✨ Features](#-features) | [📦 Installation](#-installation) | [⚙️ Configuration](#️-configuration) |
| [🛡️ Security](#-security) | [🧱 Services](#-services) | [📖 Automations](#-automation-examples) | [❓ FAQ](#-troubleshooting--faq) |
| [🧑‍💻 Development](#-development) | [💖 Credits](#-credits--acknowledgements) | [📄 License](#-license) | |

### Why use this integration?

While generic DNS updates only provide simple IP changes, this integration leverages Cloudflare APIs (REST & GraphQL) to offer deep administrative control. Manage multiple zones, workers, turnstile widgets, access policies, and Zero Trust tunnels in one cohesive dashboard without accessing complex terminals.

## ✨ Features

- **Zone Analytics**:
  - **Requests**: Real-time traffic insights.
  - **Bandwidth**: Data transfer metrics (in Megabytes).
  - **Cache Ratio**: Monitor the percentage of cached vs. uncached bandwidth (bytes).
  - **Threats Blocked**: See how many malicious requests were prevented.
  - **Unique Visitors**: Track visitor metrics.
  - **Certificate Expiration**: Monitor edge certificate expiry dates.
- **Zero Trust & Tunnels**:
  - **Tunnel Status**: Monitor status (Connected/Healthy) for Cloudflare Tunnels.
  - **Details**: Track active connection counts and connector daemon versions.
  - **Gateway Policies**: Toggle Zero Trust DNS/HTTP policies on or off.
  - **Load Balancer Pools**: View health diagnostics for origin server distributions.
  - **Registrar Domains**: Track the expiration date of domains registered via Cloudflare.
  - **DMARC / DKIM / SPF**: Real-time status sensors to verify DNS email security records.
- **Access Applications, Edge Workers & Pages**:
  - **Access Apps**: Monitor active statuses for protected assets.
  - **Workers Deployment**: Get uptime diagnostics for deployed Cloudflare Workers.
  - **Pages Deployment**: Track the live deployment state of Cloudflare Pages.
  - **Turnstile Widgets**: Monitor mode configurations.
  - **Cloudflare Images**: Monitor stored vs allowed capacities.
- **Configurable Control**:
  - **Zone Settings**: Toggles for Development Mode, Always Use HTTPS, Automatic HTTPS Rewrites, IPv6 Compatibility, Rocket Loader, WebSockets, Brotli, Hotlink Protection, and Early Hints.
  - **Security Level**: Dropdown options to force immediate strictness (`off`, `essentially_off`, `low`, `medium`, `high`, `under_attack`).
  - **Page Rules**: Disable or enable individual URL filters.
  - **Email Routing**: Toggle custom email forwarding rules on or off.
  - **WAF Rules**: Toggle specific WAF Custom rules to secure origins.
  - **Cache Rules**: Toggle specific advanced caching behavior rules.
  - **Domain Auto-Renew**: Toggle domain registration auto-renewals safely.
  - **DNS Proxy Toggle**: Switches to toggle Cloudflare CDN proxying (orange/grey cloud) for A, AAAA, and CNAME records.
  - **API Quota Monitoring**: Tracks remaining API requests and reset time to prevent rate limiting.
  - **Security Logs**: Tracks external attack properties (`Country`, `IP Address`, `Rule Triggered`).
  - **Top Threat Countries**: Expose the main origin countries of WAF security events.
- **Smart Tracking & Logic**:
  - **Automated DDNS Updates**: Automatically detects your router's public IP changes using `Home Assistant` networking infrastructure, seamlessly propagating changes onto mapped Zone A-Records (Configurable via Options Flow).
  - **Cache Management**: Instantly purge your Cloudflare Zone Cache using custom hardware buttons.

## ❤️ Support This Project

> I maintain this integration in my **free time alongside my regular job** — bug hunting, new features, testing. Test environments cost money, and every donation helps me stay independent and dedicate more time to open-source work.
>
> **This project is and will always remain 100% free.** There are no "Premium Upgrades" or subscriptions.
>
> Donations are completely voluntary — but the more support I receive, the less I depend on other income sources. 💪

<div align="center">

[![GitHub Sponsors](https://img.shields.io/badge/Sponsor%20on-GitHub-%23EA4AAA?style=for-the-badge&logo=github-sponsors&logoColor=white)](https://github.com/sponsors/FaserF)&nbsp;&nbsp;

</div>

---

## 🔌 Recommended Hardware & Ecosystem Links

| Device / Service | Integration Use Case | Link |
| :--- | :--- | :--- |
| **OpenWrt-compatible Wi-Fi 6/7 Routers & Gateways** | Native Ubus/RPC, WireGuard, SQM & presence detection in Home Assistant | [Official Device Page →](https://fabiseitz.de/go/ha-router) |
| **Home Assistant Green / Yellow Hub** | Dedicated, power-efficient 24/7 smart home appliance | [Official Device Page →](https://fabiseitz.de/go/ha-hardware) |

<!-- ha-marketplace:exclude-start -->
## 📦 Installation

### Home Assistant Marketplace (fka HACS) (Recommended)

This integration is available via the official Home Assistant **Marketplace** (HA 2026.11+) or as a custom repository.


1. Open Marketplace in Home Assistant.
2. Click the three dots in the top right corner and select **Custom repositories**.
3. Add `FaserF/ha-cloudflare` with category **Integration**.
4. Search for "Cloudflare Advanced".
5. Install and restart Home Assistant.

### Manual Installation

1. Download the latest release from the [Releases page](https://github.com/FaserF/ha-cloudflare/releases).
2. Extract the `custom_components/cloudflare` folder into your Home Assistant's `custom_components` directory.
3. Restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## ⚙️ Configuration

Adding your Cloudflare account is entirely done via the UI. **No YAML configuration is required.**

1. Navigate to **Settings > Devices & Services** in Home Assistant.
2. Click **Add Integration** and search for **Cloudflare Advanced**.
3. Choose Authentication:
   - **API Token (Recommended)**: Generate a secure scoped token.
   - **Legacy Credentials**: E-Mail address + Global API Key.
4. Select which active domain zones you wish to initialize.

## 🛡️ Security

To use the recommended API Token method, you must generate a token in your Cloudflare account.

You can jump directly to the [Cloudflare API Tokens Dashboard](https://dash.cloudflare.com/profile/api-tokens) or follow these steps manually:

1. Log in to the [Cloudflare Dashboard](https://dash.cloudflare.com/).
2. In the top right, click on your **Profile Icon** and select **My Profile**.
3. Go to the **API Tokens** tab.
4. Click **Create Token** and select **Create Custom Token**.

For a comprehensive step-by-step tutorial, refer to the official [Cloudflare Token Creation Guide](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/).

Ensure your generated API Token follows the **Principle of Least Privilege**. Grant access solely to the required scopes for your selected domains:

### Required Scopes (Zone-level)

- `Analytics` (Read) - For traffic & security metrics.
- `Zone` (Read) - For zone discovery and metadata.
- `Zone Settings` (Edit) - For performance and network toggles.
- `Page Rules` (Edit) - For URL filter management.
- `DNS` (Edit) - For DDNS updates and record control.
- `Firewall Services` (Edit) - For custom WAF rule toggles.
- `Cache Rules` (Edit) - For advanced Cache rules.
- `Email Routing` (Edit) - For email forwarding rule control.
- `Cache Purge` (Delete) - For manual cache clearing.

### Optional Scopes (Account-level)

- `Cloudflare Zero Trust` (Edit) - For Tunnels and Gateway policies.
- `Workers Scripts` (Read) - For Worker status tracking.
- `Cloudflare Pages` (Read) - For project deployment status.
- `Cloudflare Images` (Read) - For storage capacity monitoring.
- `Account Load Balancing` (Read) - For health diagnostics of LB pools.
- `Registrar` (Administration) - For domain management and auto-renew toggles.

## 🧱 Services

The integration provides powerful actions for deployment management.

### `cloudflare.purge_cache`

Purges files stored on edge cache layers.

- **`zone_id`**: (Required) Unique identifier of the domain zone.
- **`purge_everything`**: (Optional) Clears all cached elements if True (default: `true`).
- **`files`**: (Optional) Specify exact asset URLs to selectively wipe.

### `cloudflare.update_dns_record`

Updates IP targets.

- **`zone_id`**: (Required) Target Cloudflare Zone.
- **`record_id`**: (Required) Cloudflare record reference.
- **`name`**: (Required) Record name string (e.g. `sub.example.com`).
- **`type`**: (Required) Protocol format (`A`, `CNAME`, `AAAA`).
- **`content`**: (Required) Upstream destination.

### `cloudflare.create_dns_record`

Constructs completely new entries.

- **`zone_id`**: (Required) Domain reference.
- **`name`**: (Required) Title endpoint string.
- **`type`**: (Required) Schema type.
- **`content`**: (Required) IP binding.

## 📖 Automation Examples

<details>
<summary><strong>🔄 Auto-Disable Dev Mode After Hours</strong></summary>

```yaml
alias: "Cloudflare: Time Dev Mode"
trigger:
  - platform: state
    entity_id: switch.example_com_development_mode
    to: "on"
    for:
      hours: 4
action:
  - target:
      entity_id: switch.example_com_development_mode
    action: switch.turn_off
```

</details>

<details>
<summary><strong>🛡️ Respond to Threat Spikes</strong></summary>

```yaml
alias: "Cloudflare: Under Attack State"
trigger:
  - platform: numeric_state
    entity_id: sensor.example_com_threats_blocked
    above: 25
action:
  - target:
      entity_id: select.example_com_security_level
    action: select.select_option
    data:
      option: "under_attack"
```

</details>

<details>
<summary><strong>🚨 Push Alerts on VPN Tunnel Failures</strong></summary>

```yaml
alias: "Cloudflare: Tunnel Status Notification"
trigger:
  - platform: state
    entity_id: binary_sensor.tunnel_main_gateway
    to: "off"
action:
  - action: notify.notify
    data:
      title: "Tunnel Error"
      message: "Gateway link dropped."
```

</details>

## ❓ Troubleshooting & FAQ

### "Invalid Auth" during setup

Check token permissions. Tokens restricted from accessing general lists fail verification. Verify Zone read privileges.

### Why are some controls missing?

Specific operations rely upon the Tier setup in Cloudflare profiles. Free profiles lack some complex variables.

## 🧑‍💻 Development

Uses:

- `ruff` linting
- `pytest` frameworks
- `mypy` validation

## 💖 Credits & Acknowledgements

Built from the ground up to provide a complete replacement for basic dynamic IP workflows.

## 📄 License

MIT License - see the [LICENSE](LICENSE) file for details.
<!-- readme:custom-end -->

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

More sponsorship options: [https://fabiseitz.de/sponsor.html](https://fabiseitz.de/sponsor.html)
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
