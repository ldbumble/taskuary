export const deliveryLists = rows => rows.map(row => Object.fromEntries(['to','cc','bcc'].map(field =>
  [field, [...new Set(row[field].split(',').map(x => x.trim().toLowerCase()).filter(Boolean))]])));
export const describeList = row => ['To','Cc','Bcc'].flatMap(k => row[k.toLowerCase()]?.length ? [`${k} ${row[k.toLowerCase()].join(', ')}`] : []).join(' · ');
export const packs = [
  { name: 'Finance', types: ['outlook','gmail','sharepoint','intacct'], task: 'Compare an invoice with its supporting file and draft a reply.' },
  { name: 'Operations', types: ['outlook','teams','slack','gmail'], task: 'Summarize an open request and draft the next update.' },
  { name: 'Engineering', types: ['github','jira','slack','outlook'], task: 'Trace a reported issue to its source and propose a fix.' },
];
export const orderSources = (types, pack) => [...new Set([...(pack?.types || []).filter(x => types.includes(x)), ...types])];
