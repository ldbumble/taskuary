"""Plain requests, each with the tools that do it: whatever words an agent uses, the right tool is in find_tools' answer, and the answer stays short."""
import re
from taskuary import agenttools
from taskuary.store import MemoryStore

ON = 'aws azure github intacct linkedin mssql outlook sharepoint dropbox zoho_invoice pipedrive hubspot gohighlevel stripe google_drive shopify jira notion quickbooks sftp winrm docusign'
REQUESTS = [('list deals','pipedrive_get_deals pipedrive_read hubspot_get_crm_v3_objects_deals_id'),('what deals are open in the CRM','pipedrive_get_deals pipedrive_read hubspot_read gohighlevel_read gohighlevel_get_opportunities_search'),
('find a contact in GoHighLevel','gohighlevel_post_contacts_search gohighlevel_read'),('search contacts','gohighlevel_post_contacts_search hubspot_get_crm_v3_objects_contacts'),('create a sales pipeline','gohighlevel_post_opportunities_pipelines'),
('add a stage to the pipeline','gohighlevel_put_opportunities_pipelines_id'),('create a workflow automation in GHL','gohighlevel_post_workflows gohighlevel_write'),
('query the sql database','mssql'),('run a select on SQL Server','mssql'),('who signed in to Entra last week','entra_signins'),('list Microsoft 365 users','entra_users'),('unused licenses','entra_licenses'),
('Azure cost this month','azure'),('azure app logs errors','azure_logs'),('AWS bill by service','aws'),('cloudwatch logs','cloudwatch_logs'),('download a file from S3','s3_object'),
('list files in SharePoint','sharepoint_list'),('save a file to SharePoint','sharepoint_save'),('list github issues','github_issues'),('open a github issue','github_issue'),('list branches','github_branches'),
('refunds this month','stripe_refunds'),('failed payments','stripe_payments'),('stripe balance','stripe_balance'),('chargebacks due','stripe_disputes'),('monthly recurring revenue','stripe_subscriptions'),
('unpaid invoices','stripe_invoices zoho_invoices quickbooks'),('enter a bill in QuickBooks','quickbooks_bill'),('vendor list','quickbooks_vendors intacct'),('shopify orders','shopify_get_orders_json shopify_read'),
('jira ticket status','jira_item'),('comment on a jira issue','jira_comment'),('assign the ticket','jira_assign'),('notion page','notion_read'),('envelope status docusign','docusign_get_envelopes_id docusign_read'),
('upload a file by sftp','sftp_put'),('run powershell on a server','winrm'),('post on LinkedIn','propose linkedin_post'),('intacct vendors','intacct'),('create an Intacct record','intacct_create'),
('what is on my calendar tomorrow','calendar'),('schedule a meeting with Erin','set_up_meeting'),('send an email','propose'),('search old emails','search_messages read_mailbox'),('remind me next week','remind'),
('who is this person','person'),('make a chart','show'),('change a routine schedule','routines'),('sign the pdf form','sign_form'),('search the web','web_search'),('look up what we did before','past_work'),('ask the owner a question','ask_owner'),('open a website','browser')]

REQUESTS += [("read Taskuary's own log",'app_log'),('how long did requests take in the app log','app_log')]
REQUESTS += [('move an opportunity to another stage','gohighlevel_put_opportunities_id gohighlevel_write pipedrive_read'),('which customers owe us money','stripe_invoices zoho_invoices quickbooks zoho_customers'),
('how much did we spend on cloud','azure aws'),('is the web server up','winrm'),('restart a windows service','winrm'),('check if a user has an Office license','entra_licenses entra_users'),('which groups is she in','entra_groups'),
('failed logins','entra_signins'),('get a blob','azure_blob'),('read an object from a bucket','s3_object'),('server error logs','azure_logs cloudwatch_logs'),('look at a table in the warehouse','mssql'),('tables in the database','mssql'),
('close a bug on GitHub','github_close'),('my repositories','github_repos find_repos'),('check out the repo','use_repo'),('money coming to the bank from Stripe','stripe_payouts'),('credit card charges','stripe_charges'),('new customers','stripe_customers zoho_customers quickbooks hubspot_read'),
('subscriptions cancelled','stripe_subscriptions'),('chart of accounts','quickbooks_accounts intacct'),('record an expense','quickbooks_expense'),('monthly invoices total','zoho_monthly_invoices'),('update a record in Sage','intacct_update'),('what fields does the vendor object have','intacct_fields'),
('products in the store','shopify_read shopify_get_products_json'),('move ticket to done','jira_move'),('list projects','jira_projects'),('add a note to a Notion page','notion_write notion_patch_blocks_id_children'),('was the contract signed','docusign_read docusign_get_envelopes_id'),
('files on the ftp server','sftp_list'),('get a file from the ftp','sftp_get'),('find a document in Google Drive','google_drive_read google_drive_get_files'),('open the spreadsheet in SharePoint','sharepoint_file'),('save attachment to OneDrive','onedrive_save'),
('reply to the customer','propose'),('text the client','propose'),('accept the invite','answer_invite'),('find a free time slot','calendar set_up_meeting'),('make a picture','draw_image'),('start another task','new_task'),('remember this preference','remember'),
('what did the last report say','past_figures search_tasks past_work'),('read the attached pdf','read_attachment'),('save this as a skill','add_skill'),('log in to a site','browser hand_over'),
('Word','write_document'),('make a Word document','write_document'),('create an Excel spreadsheet','write_document'),('PowerPoint slides','write_document'),('a pdf report','write_document')]


def test_every_plain_request_is_answered_with_the_tool_that_does_it_in_a_short_answer():
    s = MemoryStore(); tid = s.create_task({'Title': 'Plan the week', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    for t in ON.split(): s.save_connector({'ConnectorId': s.get_connector_by_type(t)['ConnectorId'], 'Active': 1, 'Roles': 'tool', 'Secret': 'stand-in'}, 'test')
    lost, whole, sizes = [], 0, []
    for q, want in REQUESTS:
        said, ok = agenttools.find(s, tid, q), set(want.split()); sizes.append(len(said))
        if not ok & set(re.findall(r'[a-z][a-z0-9_]+', said)): lost.append(q)
        whole += bool(ok & set(re.findall(r'(?m)^([a-z][a-z0-9_]+): ', said)))
    assert not lost, lost
    assert whole >= 85 and sorted(sizes)[len(sizes) // 2] < 3500 and max(sizes) <= agenttools.CAP, (whole, sorted(sizes)[-5:])
