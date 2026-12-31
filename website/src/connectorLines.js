// WHAT EACH CONNECTION IS FOR, IN ONE LINE THAT FITS ITS CARD WHOLE (2026-12-26): a card not set up showed the start of its page's text, cut
// mid-sentence and written for a developer ("S/4HANA OData reads as reports and an agent tool - business partners, purchase..."). One line a card, by
// type: what the person gets by connecting it, in everyday words, MOST letters at most. The long text stays on the page the card opens. A new card
// gets its line here (connectorLines.test.mjs names the one that has none)
export const MOST = 58;
const LINES = `
agents: Claude Code, Codex and others do your coding tasks
builtin-voice: Your computer's own dictation. Try the microphone here
voice-vocabulary: Names and words that dictation should get right
signins: The sign-ins that Taskuary types in for your agents
alchemy-wallet: Create a wallet in Alchemy and connect this computer
outlook: Brings in your work email and sends your replies
teams: Brings in your Teams chats and sends your replies
slack_bot: Talk to Taskuary in a private Slack chat
teams_bot: Talk to Taskuary in a private Teams chat
slack: Brings in Slack messages and sends your replies
github: Brings in issues and pull requests from your repos
anthropic: Claude sorts your messages and drafts replies
openai: OpenAI's models sort your messages and draft replies
azure_openai: OpenAI's models from your company's Azure account
openrouter: Hundreds of AI models with one key
ollama: Free AI models that run on your own computer
meta: Meta's Muse Spark models, paid as you use them
chatgpt: Uses the ChatGPT plan you already pay for
typesafe: Decides where a finished report goes. It doesn't write
subq: Writes for you, and decides where a report goes
mssql: Looks up and updates your SQL Server data
telegram: Brings in Telegram chats and sends your replies
whatsapp: Brings in your WhatsApp chats and sends your replies
imessage: Brings in texts and iMessages on your Mac
gmail: Brings in your Gmail and sends your replies
imap: Brings in email from almost any other mailbox
winrm: Runs a script on another Windows computer
database: Looks things up in almost any database
robinhood: Shows your portfolio. A trade waits for your yes
aws: Reads your files and logs on Amazon's cloud
azure: Reads your files and logs on Microsoft's cloud
sharepoint: Reads your SharePoint lists and spreadsheets
google_sheets: Reads your Google Sheets for reports
smb_file: Reads and files documents on your office's shared drive
sftp: Picks up and drops off files on an SFTP server
knowledge: Answers from your own documents
handbook: Your team's ideas and know-how in one place
jira: Brings in the Jira issues assigned to you
asana: Brings in the Asana tasks assigned to you
monday: Brings in the Monday.com items assigned to you
clickup: Brings in the ClickUp tasks assigned to you
todoist: Brings in your Todoist tasks when they're due
gitlab: Brings in GitLab issues and reviews assigned to you
azdo: Brings in the Azure DevOps work assigned to you
linear: Brings in the Linear issues assigned to you
trello: Brings in the Trello cards assigned to you
notion: Shows which of your Notion pages changed
discord: Brings in Discord messages and sends your replies
sentry: Tells you when your app has a new error
pagerduty: Brings in open PagerDuty incidents
prometheus: Reports on how your servers are doing
datadog: Shows your Datadog alerts, trouble first
intacct: Reads your ledger, bills, vendors and budgets
freshbooks: Reads your invoices, clients, expenses and payments
quickbooks: Reads your books. A new bill waits for your yes
amazon_sp: Your Amazon sales, orders, stock and purchases
stripe: Your payments, payouts, refunds and subscriptions
teller: Your bank balances and transactions, through Teller
simplefin: Your bank balances and transactions, through SimpleFIN
coingecko: Current crypto prices and the day's change
frankfurter: Daily currency exchange rates, with no key
yahoo: Stock prices and history, with no key
sec_edgar: Public companies' official filings, with no key
twelvedata: Prices for stocks, currencies and crypto
alphavantage: Stock prices, free for 25 lookups a day
fred: US interest rates, inflation and jobs, with no key
finnhub: Stock prices, company news and earnings dates
polygon: Stock prices for the whole market, going far back
tiingo: Daily stock prices and financial news
fmp: Company financials and ratios
alpaca: Stock prices. It never places an order
alchemy: Crypto prices and what your wallets hold
screen: Picks out the stocks that match your rules
zoho_invoice: Drafts your monthly invoices for you to approve
exa: Lets agents search the web and read what they find
tavily: Web search that answers with its sources
firecrawl: Lets agents read a web page without the clutter
reader: Lets agents read any public web page, with no account
serper: Google search results for agents, at a low price
gemini_stt: Turns speech into text, good with names and jargon
groq_stt: Turns speech into text, very fast, with a free plan
openai_stt: Turns speech into text, accurate and cheap
deepgram: Turns speech into text, fast, with free credit to start
elevenlabs_stt: Turns speech into text in 99 languages
stt_server: Turns speech into text on your own server
tinyasr: Turns speech into text on this computer, fast and free
local_whisper: Turns speech into text on this computer, for free
openai_image: Draws pictures, with words in them you can read
azure_openai_image: Draws pictures from your company's Azure account
gemini_image: Draws pictures, and changes them when you ask
stability_image: Draws pictures at a low price each
openrouter_image: Draws pictures with many models on one key
replicate_image: Draws pictures with hundreds of models on one key
runway_image: Makes pictures and short video clips from a sentence
kling: Makes short video clips from a sentence or a picture
descript: Edits videos and podcasts by editing their words
invideo: Turns a script or an idea into a finished video
vidova: Turns your raw clips into a video ready to post
opusclip: Cuts a long video into short clips with captions
video_use: Cuts and edits the video files on this computer
xai_image: Draws pictures with the key you have from xAI
image_server: Draws pictures on your own computer, for free
xai: Grok models sort your messages and draft replies
gemini: Gemini models sort your messages and draft replies
mistral: Mistral's models sort your messages and draft replies
cohere: Cohere's models sort your messages and draft replies
hipaa_ai: Your organization's own AI, with the code it sent you
groq: Very fast answers from open AI models
together: Many open AI models with one key
fireworks_ai: Fast answers from many open AI models
cerebras: Very fast answers from open AI models
bedrock: AI models from your own Amazon account
vertex_ai: Gemini and other models from your Google Cloud
assemblyai: Turns speech into text, with free hours to start
azure_speech: Turns speech into text in your company's Azure account
amazon_transcribe: Turns speech into text in your own Amazon account
speechmatics: Turns speech into text in over 50 languages
gladia: Turns speech into text, even when languages mix
exchange: Brings in email from your company's own mail server
fastmail: Brings in your Fastmail and sends your replies
proton_mail: Brings in your Proton Mail and sends your replies
yahoo_mail: Brings in your Yahoo Mail and sends your replies
mailgun: Brings in the email that Mailgun receives for you
sendgrid: Brings in the email that SendGrid receives for you
google_chat: Brings in Google Chat messages and sends your replies
mattermost: Brings in Mattermost messages and sends your replies
matrix: Brings in Matrix messages and sends your replies
signal: Brings in your Signal messages
zoom_chat: Brings in your Zoom messages and mentions
webex: Brings in your Webex messages and mentions
rocketchat: Brings in Rocket.Chat messages and sends your replies
bitbucket: Brings in reviews and issues that wait on you
jenkins: Shows which builds passed or failed, and why
circleci: Shows which builds failed, and why
buildkite: Shows which builds passed or failed
docker_hub: Shows your Docker images and their downloads
sonarqube: Shows your code's quality checks and problems
sentry_mcp: Lets agents look into your app's errors
postman: Lets agents run the requests you saved in Postman
socket_dev: Lets agents check that a code package is safe to add
stytch: Lets agents set up your app's sign-in
jam_dev: Lets agents read your bug reports in full
greptile: Reviews your pull requests and shows what it found
greptile_mcp: Lets agents read reviews of your pull requests
github_mcp: Lets agents work on your repos and pull requests
pagerduty_mcp: Lets agents check incidents and who is on call
basecamp_todos: Brings in your Basecamp to-dos and mentions
basecamp: Lets agents read and post in your Basecamp projects
ms_planner: Brings in the Planner tasks assigned to you
smartsheet: Brings in the Smartsheet rows that name you
smartsheet_mcp: Lets agents read and update your sheets
airtable: Brings in Airtable rows as they change
airtable_mcp: Lets agents read and update your Airtable
wrike: Brings in the Wrike tasks assigned to you
wrike_mcp: Lets agents find, add and update Wrike tasks
shortcut: Brings in the Shortcut stories you own
github_projects: Brings in the GitHub Projects items assigned to you
notion_mcp: Lets agents search and write your Notion pages
linear_mcp: Lets agents find, add and update Linear issues
atlassian: Lets agents work in your Jira and Confluence
monday_mcp: Lets agents read and update your Monday.com boards
todoist_mcp: Lets agents add, find and finish your Todoist tasks
postgresql: Looks things up in your PostgreSQL database
mysql: Looks things up in your MySQL or MariaDB database
snowflake: Looks things up in your Snowflake data
bigquery: Looks things up in your BigQuery data
mongodb: Looks things up in your MongoDB, and changes nothing
dynamodb: Looks things up in your DynamoDB, and changes nothing
clickhouse: Looks things up in your ClickHouse data
redis: Looks things up in your Redis, and changes nothing
gcp: Shows your projects, services and logs on Google Cloud
kubernetes: Shows what is running on your Kubernetes
cloudflare: Lets agents manage your sites and domains
digitalocean: Shows your servers, apps, domains and bill
vercel_api: Shows your Vercel projects and what went live
vercel: Lets agents check what went live and why it failed
netlify: Lets agents put your sites online
heroku: Shows your Heroku apps and their releases
terraform_cloud: Shows your Terraform runs and how they ended
netsuite: Reads your NetSuite records for reports
sap: Reads your SAP partners, orders and journal entries
salesforce: Brings in Salesforce cases and tasks assigned to you
hubspot: Brings in HubSpot tickets and tasks assigned to you
servicenow: Brings in the ServiceNow incidents assigned to you
dynamics365: Reads your accounts, contacts, deals and cases
bamboohr: Reads your staff directory and who is off today
workday: Reads your staff, teams and custom reports
adp: Reads your staff, pay statements and time cards
epic: Reads the patient records your organization allows
cerner: Reads the patient records your organization allows
pointclickcare: Reads your facilities, residents and census
stripe_mcp: Lets agents look up payments and make payment links
close_crm: Lets agents look up and update your sales leads
attio: Lets agents look up and update your contacts
apollo: Lets agents find people and companies to contact
lever: Tells you when your candidates move forward
lattice: Shows reviews and the tasks due from you
xero: Lets agents look up your invoices, bills and reports
bill_com: Lets agents check bills that wait on your approval
expensify: Lets agents look up your expense reports
ramp: Lets agents find card charges and missing receipts
brex: Lets agents find expenses, receipts and budgets
avalara: Lets agents work out sales tax
deel: Lets agents look up staff, contracts and payroll
greenhouse: Lets agents look up candidates and interviews
ashby: Lets agents look up candidates and interviews
gohighlevel: Reads your sales pipeline, contacts and workflows
pipedrive: Reads your deals, contacts and activities
copper: Reads your contacts, deals and tasks
paddle: Reads your subscriptions and payments
chargebee: Reads your subscriptions and unpaid invoices
recurly: Reads your subscriptions and overdue accounts
zuora: Reads your accounts, subscriptions and invoices
gong: Reads your sales calls and what was said
veeva: Reads your Veeva Vault documents
plaid: Reads the balances of a bank linked through Plaid
ibkr: Shows your Interactive Brokers accounts and holdings
schwab: Shows your Schwab accounts, holdings and orders
tradier: Shows prices and holdings. It never places an order
eodhd: Daily stock prices from markets around the world
marketstack: Daily stock prices from over 70 markets
intrinio: Company financials and stock prices
benzinga: Market news and earnings dates
mercury: Your Mercury balances and transactions
mercury_mcp: Lets agents look up your Mercury accounts
grafana: Lets agents read your dashboards and alerts
elastic: Searches the data you keep in Elasticsearch
new_relic: Lets agents look into your app's errors and speed
splunk: Runs your saved Splunk searches
honeycomb: Lets agents find out why your app is slow
dynatrace: Shows the problems Dynatrace has found
better_stack: Shows which sites are down and who is on call
uptimerobot: Shows which of your sites are up or down
datadog_mcp: Lets agents look into logs, alerts and incidents
perplexity: Answers questions from the web, with sources
serpapi: Google results in the exact order people see them
browserbase: Gives agents a web browser in the cloud
brave_search: Web search for agents, 2,000 free a month
apify: Collects data from websites with ready-made tools
scrapingbee: Reads web pages that block other tools
oxylabs: Reads web pages and search results for agents
google_drive: Finds files in your Google Drive
onedrive: Finds files in your OneDrive
dropbox: Lets agents find, read and sort your Dropbox files
box: Finds and reads your Box files
egnyte: Lets agents find and read your company's files
coda: Reads your Coda docs and tables
office365_files: Finds files that others share with you
obsidian: Reads the Obsidian notes on this computer
shopify: Brings in Shopify orders that still need to ship
square: Brings in payment disputes that need your answer
paypal: Brings in payment disputes that need your answer
paypal_mcp: Lets agents look up your PayPal account
twilio: Brings in texts to your Twilio number
docusign: Brings in documents that wait for your signature
zoom: Shows your Zoom meetings and recordings
calendly: Tells you who booked time with you
calendly_mcp: Lets agents look up your bookings
intercom: Brings in customer chats assigned to you
intercom_mcp: Lets agents look up your customer chats
zendesk: Brings in the support tickets that wait on you
freshdesk: Brings in the support tickets that wait on you
front: Brings in the conversations assigned to you
helpscout: Brings in the customer emails assigned to you
gorgias: Brings in the shoppers' questions assigned to you
helpscout_mcp: Lets agents search your customer conversations
gorgias_mcp: Lets agents look up your tickets and orders
toggl: Shows who worked on what, and for how long
harvest: Shows hours, project budgets and invoices
clockify: Shows hours and projects
shipstation: Brings in orders that still need to ship
figma: Lets agents read your designs and build from them
miro: Lets agents read your boards and draw on them
granola_notes: Brings in each finished meeting with its transcript
fireflies_notes: Brings in each finished meeting with its transcript
meetily: Brings in each finished meeting with its transcript
granola: Lets agents search your meeting notes
fireflies: Lets agents search what was said in meetings
webflow: Lets agents edit and publish your website
wix: Lets agents manage your Wix site, store and bookings
klaviyo: Lets agents see how your email campaigns did
bitly: Lets agents shorten links and count their clicks
sanity_cms: Lets agents edit the content of your website
amplitude: Lets agents see how people use your product
mixpanel: Lets agents see how people use your product
ringcentral: Brings in voicemails, texts and missed calls
aircall: Brings in missed calls and voicemails
dialpad: Brings in missed calls and voicemails
typeform: Brings in each new answer to your forms
jotform: Brings in each new answer to your forms
surveymonkey: Brings in each new answer to your surveys
tally: Brings in each new answer to your forms
google_forms: Brings in each new answer to your forms
aircall_mcp: Lets agents look up your calls and contacts
typeform_mcp: Lets agents read your forms and their answers
jotform_mcp: Lets agents read your forms and their answers
tally_mcp: Lets agents build forms and read their answers
ups: Shows where a UPS package is
fedex: Shows where a FedEx package is
usps: Shows where a USPS package is
ahrefs: Shows how your site ranks and who links to it
ahrefs_mcp: Lets agents look up your site's ranking and links
google_analytics: Shows who visits your site and what they read
openseo: Finds search words and checks where your site ranks
search_console: Shows how people find your site on Google
google_ads: Shows what your Google ads cost and bring in
meta_ads: Shows what your Facebook and Instagram ads bring in
segment: Shows where your customer data goes, and if it arrives
posthog: Lets agents see how people use your product
ebay: Shows your eBay orders, payouts and what to ship
etsy: Shows your Etsy orders, listings and reviews
woocommerce: Brings in store orders that still need to ship
bigcommerce: Brings in store orders that still need to ship
toast: Shows your restaurant's orders, menus and staff hours
clover: Shows your orders, payments and refunds
mailchimp: Shows who opened and clicked your emails
kit: Shows your subscribers and how your emails did
canva: Lets agents make and export your designs
vimeo: Shows your videos, plays and comments
deepseek: Capable AI models at a very low price
linkedin: Posts to your LinkedIn once you approve it
bluesky: Reads your Bluesky feed and posts to it
mastodon: Reads your Mastodon feed and posts to it
strava: Shows your workouts, fitness and training load
threads: Brings in replies and mentions on Threads
reddit: Brings in Reddit replies, mentions and messages
youtube: Brings in new comments on your videos
discourse: Brings in forum replies and mentions for you
substack: Reads the posts of your Substack
instagram: Brings in comments on your Instagram posts
facebook_pages: Brings in your Page's comments and messages
tiktok: Shows how your TikTok videos are doing
x: Brings in the posts that mention you
wordpress: Brings in comments that wait for your approval
ghost: Reads your Ghost posts, members and newsletters
nvidia_nim: Open AI models from NVIDIA, with free credits
sambanova: Fast answers from open AI models, with a free plan
deepinfra: Open AI models at low prices
novita: Many open AI models with one key
hyperbolic: Open AI models at a low price
huggingface: Lets agents find AI models, data and papers
treg: Thousands of tools for agents, paid per use
monid: Data from many sites for agents, paid per use
reason_network: Your agents and your teammates' agents talk
agent_desktop: Lets agents use the apps on this computer
zapier: Lets agents act in thousands of other apps
make: Lets agents run your Make.com scenarios
oracle: Looks things up in your Oracle, and changes nothing
cockroachdb: Looks things up in your CockroachDB, and changes nothing
duckdb: Looks things up in DuckDB and CSV files here
neo4j: Looks things up in your Neo4j, and changes nothing
supabase: Lets agents work with your Supabase data
neon: Lets agents work with your Neon databases
looker: Reads your Looker charts and dashboards
tableau: Reads your Tableau charts and their data
powerbi: Reads your Power BI reports and their data
metabase: Reads your Metabase questions and dashboards
databricks: Shows your Databricks jobs and how they ended
dbt_cloud: Shows your dbt jobs and what failed
fivetran: Shows if your data syncs are working
zulip: Brings in Zulip messages and mentions for you
line: Brings in messages to your LINE account
brightdata: Reads web pages and search results for agents
diffbot: Turns a web page into clean text
centralreach: Reads your clients, staff, schedule and billing
euka: Shows your TikTok Shop creators, ads and videos
euka_mcp: Lets agents manage your TikTok Shop creators
merchant_center: Shows how your products do on Google Shopping
bing_webmaster: Shows how people find your site on Bing
fathom: Reads your recorded meetings and their to-dos
textline: Reads your customer texts. A reply waits for your yes
sweepwidget: Shows your giveaways, entries and winners
square_mcp: Lets agents look up your payments and orders
`;
const BY = Object.freeze(Object.fromEntries(LINES.trim().split("\n").map((l) => { const i = l.indexOf(": "); return [l.slice(0, i), l.slice(i + 2)]; })));
export const lineOf = (type) => (Object.hasOwn(BY, type) ? BY[type] : "");
export const LINE_TYPES = Object.freeze(Object.keys(BY));
