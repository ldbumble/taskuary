# Software used by software and SaaS teams

| Job | What it does | Commonly seen |
|---|---|---|
| Track work | Records a bug, owner, priority and target release | Jira, GitHub Issues, Linear |
| Review code | Holds a proposed change, its discussion and merge history | GitHub, GitLab |
| Build and test | Runs automated checks and produces versioned builds | GitHub Actions, Jenkins, GitLab CI |
| Configure environments | Describes infrastructure and records proposed changes | Terraform, Puppet |
| Control a rollout | Turns features on for selected tenants or user groups | LaunchDarkly, Unleash |
| Monitor service health | Collects measurements and shows trends behind alerts | Prometheus, Grafana, Datadog |
| Page the on-call team | Routes an alert and records who acknowledged it | PagerDuty, Grafana IRM |
| Handle support | Keeps the customer conversation and case history | Zendesk, Intercom |
| Track commercial relationships | Holds account contacts, opportunities and renewal forecasts | Salesforce, HubSpot |
| Bill subscribers | Records plans, invoices, payments and credits | Stripe Billing, Chargebee |
| Manage identity | Connects an organization's sign-in and access policies to its apps | Okta, Microsoft Entra ID |

A support reply might say “fixed in PR 83” while the ticket stays open. The PR records the code change. A deployment record shows where it landed, and the rollout records show who can use it. The support case may still be waiting for confirmation from the affected tenant.
