# Systems behind freight messages

| Job | What it does | Commonly seen |
|---|---|---|
| Order management | Records what was ordered, quantities and requested dates | SAP, Microsoft Dynamics, Oracle E-Business Suite |
| Transportation management (TMS) | Plans loads, tenders freight and records carrier acceptance | Oracle Transportation Management, SAP Transportation Management |
| Warehouse management (WMS) | Directs picking, packing, receiving and stock movements | Manhattan Active Warehouse Management, Blue Yonder WMS |
| Dock scheduling | Reserves a slot for a truck at a particular facility | Facility booking portals, shared appointment calendars |
| Track and trace | Combines carrier milestones or location signals into shipment updates | Carrier portals, project44, FourKites |
| Exchange documents | Shares bills of lading, receipts and exception photos | SharePoint, carrier document portals |
| Reconcile costs | Matches freight invoices to load references and quoted rates | Accounting systems, QuickBooks, Excel |

## One order, several records

A buyer orders 12 pallets under PO 410. The warehouse ships eight today and four tomorrow. Two tracking numbers can be correct even though both messages carry PO 410. A delivery confirmation for the first eight leaves four pallets outstanding on the order.

“Label created” can appear as soon as a sender books a shipment. A carrier pickup scan, an arrival estimate and a warehouse receipt each describe a different step.
