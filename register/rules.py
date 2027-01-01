# Step chains per service, and the one check of whether a step is done (used by daily_scan.py and merge_progress.py).
#
# Two rules for every step (Maxwell, 18 Dec 2026):
#  1. A step names a role, never a person: "surveyor" (surveying work) or "admin" (bills, admin, chases).
#     Anyone else (client, RPA, council, ...) means we are waiting: the step is a status, never a task.
#  2. A step must be provable done by the scan. Every step lists the exact change that proves it; a step the scan
#     could not see done is reworded until it can, or left out.
#
# Each step: (task, role, proofs). Any one proof is enough:
#   "file: a, b"         a file in the job folder whose name contains any phrase ("a+b": contains a and b)
#   "photos"             photo files in the job folder
#   "out <party>: rx"    an email we sent to that party whose subject matches the regex
#   "in <party>: rx"     an email from that party whose subject matches the regex
#   "invoice"            a fee account raised on the job: the job's nth invoice proves its nth "invoice" step
# Parties: client, RPA, council, solicitor, utility, PINS, VOA, buyer, any.
# The next action on a job = the step after the last one proven.
import re as _re

FRONT = [
 ("Reply to the enquiry", "admin", ["out client: ."]),
 ("Send the fee proposal and terms of engagement", "surveyor",
  ["out client: terms|conditions of engagement|fee proposal|quotation|\\bquote\\b",
   "file: terms of engagement, conditions of engagement, fee proposal, tob"]),
 ("Wait for the client to sign the terms", "client",
  ["file: signed tob, signed terms, signed conditions, signed coe, terms+signed, conditions of engagement+signed",
   "in client: signed"]),
]
GRANT_PREREQ = [
 ("Get agent permission for Banks on the client's Rural Payments account", "admin",
  ["in RPA: permission", "in client: permission|\\bsbi\\b", "file: permission"]),
 ("If needed: apply for first registration at Land Registry", "surveyor", ["file: first registration, fr1"]),
 ("If needed: send the RPA the land changes", "surveyor",
  ["out RPA: land change|land cover|rle1|boundar|add land", "file: rle1, land change form"]),
 ("Wait for the RPA to update the land", "RPA", ["in RPA: land (change|update)|rle1|map(s|ping)? (has|have been)? ?updated"]),
]
GRANT_SUBMIT = ("Review and submit on Rural Payments", "surveyor",
                ["in RPA: acknowledg|application (reference|number|received|submitted)|received your application",
                 "file: application summary, submission confirmation"])
CLAIM_PAID = ("Wait for the RPA to pay the claim", "RPA",
              ["in RPA: payment|remittance|paid|claim (has been )?approved", "file: remittance"])

# ---------------- what proves a planning application was sent
# Not an invitation to submit, a request for more, a pre-application, a neighbour's application or an account email
_NOT_SENT = (r"^(?!.*(pre[- ]?app|invit|request|requir|further|more information|incomplete|\binvalid|not (yet |been )?(valid|received|"
             r"registered|submitted)|unable|cannot|please|how to|consult|neighbour|comment|quer|draft|before|account|password|newsletter))")
SENT_TO_COUNCIL = ("out council: " + _NOT_SENT + r".*(submission of .*(application|notification|discharge)|"
                   r"(application|notification|conditions?) submission|submitting .*application)")
COUNCIL_HAS_IT = ("in council: " + _NOT_SENT + r".*(acknowledg.*application|application.*(acknowledg|received|registered|validated)|"
                  r"received your (\w+ )?application|\bvalid application)")
PORTAL_HAS_IT = ("in any: " + _NOT_SENT + r".*((planning portal|pp-\d).*(submi|received|receipt|confirmation)|"
                 r"(submi(tted|ssion)|receipt).*(planning portal|pp-\d)|submission (received|confirmation)|application (has been )?submitted)")
SUBMITTED = [PORTAL_HAS_IT, SENT_TO_COUNCIL, COUNCIL_HAS_IT, "file: portal receipt, planning portal, pp-"]
# a council acknowledgement names the permission or approval applied for: it is not the decision
_DECIDED = r"in council: ^(?!.*(acknowledg|application.*(received|registered|validated)|received your|pre[- ]?app|submission)).*"

STEPS = {
'Grants - Countryside Stewardship Capital': [
 ("Request the SBI, field numbers, item list and photos from the client", "admin",
  ["out client: \\bsbi\\b|field|item|information|photos"]),
 ("Wait for the client's information", "client", ["in client: \\bsbi\\b|field|item|information|photos|map"]),
 ("Get 3 quotes per item (or note standard costs)", "surveyor", ["file: quote, quotation"]),
 ("Photograph the proposed item locations", "surveyor", ["photos"]),
 ("Mark the items on the Capital Grant Plan map", "surveyor", ["file: capital grant plan, grant plan"]),
 ("Complete the Capital Grant table", "surveyor", ["file: capital grant table, capital grants table"]),
 ("If needed: request the Catchment Sensitive Farming support letter", "surveyor",
  ["out any: catchment sensitive|\\bcsf\\b", "file: csf"]),
 ("Send the draft to the client for approval", "surveyor", ["out client: draft"]),
 GRANT_SUBMIT,
 ("Wait for the RPA offer", "RPA", ["in RPA: offer|agreement (document|offer)|accept by"]),
 ("Send the offer to the client", "surveyor", ["out client: offer|agreement"]),
 ("Wait for the client to accept the offer", "client",
  ["in RPA: accepted|acceptance", "in client: accept", "file: agreement document, agreement summary, signed agreement, agreement+accepted"]),
 ("Raise the fee account for the application", "admin", ["invoice"]),
 ("Wait for the client's invoices, bank statements and photos of the finished works", "client",
  ["file: bank statement, receipt, proof of payment"]),
 ("Prepare and submit the claim", "surveyor",
  ["in RPA: claim (received|submitted|acknowledg|reference)", "file: claim summary, claim form, payment claim"]),
 CLAIM_PAID,
 ("Raise the claim fee account", "admin", ["invoice"]),
],
'Grants - Countryside Stewardship Mid Tier': [
 ("Request the land data, existing agreements and field maps from the client", "admin",
  ["out client: land|agreement|map|field|information"]),
 ("Wait for the client's information", "client", ["in client: land|agreement|map|field|information"]),
 ("Draft the options and payment calculation", "surveyor", ["file: mid tier+calculat, mid tier+options, options calculator, options pack"]),
 ("Send the options to the client to agree", "surveyor", ["out client: option|draft"]),
 ("Wait for the client to agree the options", "client", ["in client: option|draft|agree|approv"]),
 GRANT_SUBMIT,
 ("Wait for the agreement offer", "RPA", ["in RPA: offer|agreement (document|offer)|accept by"]),
 ("Send the offer to the client", "surveyor", ["out client: offer|agreement"]),
 ("Wait for the client to accept the offer", "client", ["in RPA: accepted|acceptance", "in client: accept", "file: agreement document, agreement summary, signed agreement, sfi agreement, mid tier agreement"]),
 ("Raise the fee account", "admin", ["invoice"]),
 ("Prepare and submit the annual revenue claim", "surveyor",
  ["in RPA: (revenue )?claim (received|submitted|acknowledg)", "file: revenue claim"]),
 ("Raise the annual claim fee account", "admin", ["invoice"]),
],
'Grants - Countryside Stewardship (type not stated)': [
 # proven by the job leaving this service: once the Service is set, the job runs on that service's chain
 ("Set the service on the master: Capital or Mid Tier", "admin", []),
],
'Grants - SFI': [
 ("Save the land parcels and existing agreements from Rural Payments", "surveyor",
  ["file: land parcel, parcels, land data, existing agreement"]),
 ("Draft the SFI actions and payments in the SFI calculator", "surveyor", ["file: sfi calculator, sfi+calculat, options pack"]),
 ("Send the SFI actions to the client to agree", "surveyor", ["out client: \\bsfi\\b|action|draft"]),
 ("Wait for the client to agree the actions", "client", ["in client: \\bsfi\\b|action|draft|agree|approv"]),
 GRANT_SUBMIT,
 ("Wait for the agreement offer", "RPA", ["in RPA: offer|agreement (document|offer)|accept by"]),
 ("Send the offer to the client", "surveyor", ["out client: offer|agreement"]),
 ("Wait for the client to accept the offer", "client", ["in RPA: accepted|acceptance", "in client: accept", "file: agreement document, agreement summary, signed agreement, sfi agreement, mid tier agreement"]),
 ("Raise the fee account", "admin", ["invoice"]),
 ("Prepare and submit the annual declaration", "surveyor",
  ["in RPA: declaration|(revenue )?claim (received|submitted|acknowledg)", "file: annual declaration, revenue claim"]),
 ("Raise the annual declaration fee account", "admin", ["invoice"]),
],
'Grants - FETF': [
 ("Send the client the item list from the current FETF catalogue", "surveyor", ["out client: item|fetf"]),
 ("Get quotes for each item", "surveyor", ["file: quote, quotation"]),
 GRANT_SUBMIT,
 ("Wait for the outcome", "RPA", ["in RPA: offer|agreement|outcome|successful|unsuccessful"]),
 ("Send the offer to the client", "surveyor", ["out client: offer|agreement"]),
 ("Wait for the client's invoices, proof of payment, serial numbers and photos", "client",
  ["file: proof of payment, bank statement, serial number, receipt"]),
 ("Prepare and submit the claim", "surveyor",
  ["in RPA: claim (received|submitted|acknowledg|reference)", "file: claim summary, claim form, payment claim"]),
 CLAIM_PAID,
 ("Raise the fee account", "admin", ["invoice"]),
],
'Grants - Other (FTF, IFP, slurry, calf housing, BPS)': [
 ("Get quotes or costings", "surveyor", ["file: quote, quotation, costing, budget"]),
 ("Prepare the application", "surveyor", ["file: application form, application+draft, full application, expression of interest"]),
 ("Review and submit the application", "surveyor",
  ["in any: acknowledg|application (reference|number|received|submitted)|received your application",
   "file: submission confirmation, application summary"]),
 ("Wait for the outcome", "RPA", ["in any: offer|outcome|successful|unsuccessful|grant funding agreement"]),
 ("Send the offer to the client", "surveyor", ["out client: offer|agreement"]),
 ("Prepare and submit the claim", "surveyor",
  ["in any: claim (received|submitted|acknowledg|reference)", "file: claim summary, claim form, payment claim"]),
 ("Raise the fee account", "admin", ["invoice"]),
],
'Planning - Application / advice': [
 ("Visit the site: measure and photograph", "surveyor", ["photos", "file: site visit, site notes, measured survey"]),
 ("Request clearances for any pylons, mains or pipes", "surveyor", ["out any: clearance|asset|search|pylon|pipeline|cable"]),
 ("If needed: commission the specialist reports (BNG, flood risk, ecology, drainage, highways)", "surveyor",
  ["file: bng, biodiversity, flood risk assessment, ecolog, bat survey, drainage strategy, highways, transport statement"]),
 ("Draw the site location and block plans", "surveyor", ["file: location plan, block plan, site plan"]),
 ("Draw the elevations and floor plans", "surveyor", ["file: elevation, floor plan, floorplan"]),
 ("Write the planning statement", "surveyor", ["file: planning statement, design and access, planning report"]),
 ("Send the drafts to the client for approval", "surveyor", ["out client: draft"]),
 ("Complete the forms and ownership certificate", "surveyor", ["file: notice 1, ownership certificate, application form"]),
 ("Pay the fee and submit on the Planning Portal", "surveyor", SUBMITTED),
 ("Wait for the council to validate the application", "council", ["in council: " + _NOT_SENT + r".*(\bvalid|application.*\bregistered)"]),
 ("Wait for the council's decision", "council", [_DECIDED + r"(decision|(?<!prior )(?<!for )approv|granted|refus)", "file: decision notice"]),
 ("Send the decision and advice to the client", "surveyor", ["out client: decision|approv|granted|refus|permission"]),
 ("Raise the fee account", "admin", ["invoice"]),
],
'Planning - Prior approval / Class Q': [
 ("Visit the site: measure and photograph the building", "surveyor", ["photos", "file: site visit, site notes, measured survey"]),
 ("Draw the existing and proposed plans and elevations", "surveyor", ["file: elevation, floor plan, floorplan, site plan"]),
 ("Write the prior approval report", "surveyor", ["file: prior approval, class q+report"]),
 ("Send the draft to the client for approval", "surveyor", ["out client: draft"]),
 ("Submit the notification and pay the fee", "surveyor", SUBMITTED),
 ("Wait for the 56-day determination", "council", [_DECIDED + r"(decision|determin|(?<!prior )(?<!for )approv|granted|refus|not required)"]),
 ("Send the decision and advice to the client", "surveyor", ["out client: decision|determin|approv|granted|refus"]),
 ("Raise the fee account", "admin", ["invoice"]),
],
'Planning - Lawful development (CLEUD)': [
 ("Gather the evidence of use (photos, records, aerial images, witnesses)", "surveyor", ["file: evidence, aerial, witness"]),
 ("Wait for the client to sign the statutory declaration", "client", ["file: statutory declaration+signed, signed+statutory declaration"]),
 ("Write the CLEUD report", "surveyor", ["file: cleud, lawful development"]),
 ("Submit the application and pay the fee", "surveyor", SUBMITTED),
 ("Wait for the decision", "council", [_DECIDED + r"(decision|certificate|granted|refus)"]),
 ("Send the decision and advice to the client", "surveyor", ["out client: decision|certificate|granted|refus"]),
 ("Raise the fee account", "admin", ["invoice"]),
],
'Planning - Discharge of conditions': [
 ("Prepare the details or reports for each condition", "surveyor", ["file: discharge, condition+details"]),
 ("Submit the discharge application", "surveyor", SUBMITTED),
 ("Wait for the decision", "council", [_DECIDED + r"(decision|discharg|(?<!for )approv|refus)"]),
 ("Send the decision to the client", "surveyor", ["out client: decision|discharg|approv|refus"]),
 ("Raise the fee account", "admin", ["invoice"]),
],
'Planning - Appeal / enforcement': [
 ("Send the client advice on appeal or resubmission", "surveyor", ["out client: appeal|resubmi|enforcement|refus"]),
 ("Write and submit the appeal statement", "surveyor", ["in PINS: start letter|appeal (reference|received|valid)", "file: statement of case, appeal statement"]),
 ("Wait for the appeal decision", "PINS", ["in PINS: decision|allowed|dismissed", "file: appeal decision"]),
 ("Send the appeal decision and advice to the client", "surveyor", ["out client: decision|allowed|dismissed"]),
 ("Raise the fee account", "admin", ["invoice"]),
],
'Utilities & compensation - Gas, electric, water, telecoms': [
 ("Send the client advice on the utility's letter and plans", "surveyor",
  ["out client: wayleave|easement|cable|pipeline|pipe|works|offer|notice|compensation|\\bmast\\b"]),
 ("Negotiate the offer or easement terms with the utility", "surveyor",
  ["out utility: terms|offer|easement|wayleave|heads", "file: heads of terms, easement, wayleave"]),
 ("Record the condition of the land before works", "surveyor", ["file: photographic record, schedule of condition", "photos"]),
 ("Inspect the reinstatement after works", "surveyor", ["file: reinstatement"]),
 ("Calculate the crop loss and disturbance", "surveyor", ["file: crop loss, disturbance, claim+calculat"]),
 ("Write and submit the statement of claim", "surveyor", ["out utility: claim", "file: statement of claim, claim form"]),
 ("Wait for the utility to settle", "utility", ["in utility: settle|agreed|payment|paid|remittance", "file: remittance, settlement"]),
 ("Raise the fee account", "admin", ["invoice"]),
],
'Utilities & compensation - Offshore wind / transmission': [
 ("Send the client advice on the notice or consultation", "surveyor",
  ["out client: consultation|notice|survey|cable|wind|heads of terms|\\bhots?\\b|licen[cs]e"]),
 ("Write the consultation response", "surveyor", ["file: consultation response"]),
 ("Negotiate and sign the heads of terms", "surveyor", ["file: heads of terms"]),
 ("Wait for the client to sign the access licence", "client", ["file: licence+signed, signed+licence, lic_"]),
 ("Record the condition and attend the surveys", "surveyor", ["file: photographic record, schedule of condition", "photos"]),
 ("Send the timesheet and claim fees from the developer", "surveyor", ["file: timesheet, diary of costings"]),
 ("Review the option or deed of grant redlines with the solicitors", "surveyor", ["file: deed of grant, redline, option agreement"]),
 ("Submit the compensation claim", "surveyor", ["file: compensation claim, compensation+claim"]),
 ("Raise the fee account to the developer", "admin", ["invoice"]),
],
'Development / promotion': [
 ("Appraise the development potential", "surveyor", ["file: appraisal, development options"]),
 ("Submit the site to the call for sites", "surveyor", ["out council: call for sites|local plan", "file: call for sites"]),
 ("Negotiate the option or promotion agreement", "surveyor", ["file: option agreement, promotion agreement"]),
 ("Raise the fee account", "admin", ["invoice"]),
],
'Valuation': [
 ("Download the title and plan from Land Registry", "surveyor", ["file: official copy, title plan, oc1"]),
 ("Inspect: measure and photograph", "surveyor", ["photos", "file: site notes, inspection notes, floor area"]),
 ("Research the comparables and do the workings", "surveyor", ["file: comparable, workings, residual"]),
 ("Write the draft report", "surveyor", ["file: valuation report+draft, draft+valuation, valuation report+.docx"]),
 ("Sign off and issue the report", "surveyor", ["out any: valuation|report", "file: valuation report+.pdf, valuation+.pdf"]),
 ("Raise the fee account", "admin", ["invoice"]),
],
'Agency - sale / letting': [
 ("Send the client the marketing appraisal and price advice", "surveyor",
  ["out client: appraisal|price|guide", "file: marketing appraisal, market appraisal"]),
 ("Wait for the client to sign the agency agreement", "client", ["file: agency agreement+signed, signed+agency agreement", "in client: agency agreement"]),
 ("Get the title, plans and lotting plan", "surveyor", ["file: official copy, sale plan, lotting"]),
 ("Photograph or drone the property", "surveyor", ["photos"]),
 ("Write the particulars", "surveyor", ["file: particulars, brochure"]),
 ("Launch the marketing on Rightmove", "surveyor", ["in any: rightmove", "file: rightmove"]),
 ("Send the offers to the client", "surveyor", ["out client: offer"]),
 ("Issue the memorandum of sale to the solicitors", "surveyor", ["out solicitor: memorandum|sale agreed", "file: memorandum of sale"]),
 ("Wait for the solicitors to complete", "solicitor", ["in solicitor: complet"]),
 ("Raise the fee account on completion", "admin", ["invoice"]),
],
'Landlord & tenant': [
 ("Agree the heads of terms", "surveyor", ["file: heads of terms"]),
 ("Draft the agreement (FBT, AST, licence, lease)", "surveyor",
  ["file: tenancy, fbt, farm business, ast, licence, lease, grazing"]),
 ("Send the agreement for signature", "surveyor", ["out any: tenancy|agreement|licen[cs]e|lease|signature|sign"]),
 ("Wait for the signed agreement", "client", ["file: signed", "in any: signed"]),
 ("Do the inventory or schedule of condition", "surveyor", ["file: inventory, schedule of condition"]),
 ("Raise the fee account", "admin", ["invoice"]),
],
'Boundaries & Land Registry plans': [
 ("Download the title and title plan", "surveyor", ["file: official copy, title plan, oc1"]),
 ("Measure on site", "surveyor", ["photos", "file: measure, site notes"]),
 ("Draw the Land Registry compliant or boundary plan", "surveyor", ["file: land registry plan, boundary plan, lr plan"]),
 ("Send the plan to the client or solicitor", "surveyor", ["out client: plan", "out solicitor: plan"]),
 ("Raise the fee account", "admin", ["invoice"]),
],
'Rates & council tax': [
 ("Submit the check or challenge to the VOA", "surveyor", ["in VOA: acknowledg|received|check|challenge", "out VOA: check|challenge"]),
 ("Wait for the VOA decision", "VOA", ["in VOA: decision|outcome|result"]),
 ("Send the decision and advice to the client", "surveyor", ["out client: decision|outcome|voa|rateable|council tax"]),
 ("Raise the fee account", "admin", ["invoice"]),
],
'Expert witness': [
 ("Agree the instructions and terms", "surveyor", ["file: letter of instruction, instructions"]),
 ("Review the documents and inspect", "surveyor", ["photos", "file: bundle, inspection notes"]),
 ("Write the draft report", "surveyor", ["file: report+draft, draft+report"]),
 ("Sign and issue the report", "surveyor", ["out solicitor: report", "file: report+.pdf"]),
 ("Raise the fee account", "admin", ["invoice"]),
],
}

# old step names still on the master, job cards and staff overrides -> today's step (history keeps lining up)
RENAMED = {
 'log enquiry and call / email the client back': 'Reply to the enquiry',
 'send fee proposal and terms of engagement': 'Send the fee proposal and terms of engagement',
 'chase signed terms': 'Wait for the client to sign the terms',
 'send and get signed conditions of engagement': 'Wait for the client to sign the terms',
 'issue c-ref and create job folder': 'Wait for the client to sign the terms',
 "check client's rural payments account: sbi, agent permissions for banks": "Get agent permission for Banks on the client's Rural Payments account",
 'if needed: get the land registered at land registry (first registration)': 'If needed: apply for first registration at Land Registry',
 'if needed: update land with the rpa (land cover, field boundaries, add land to sbi)': 'If needed: send the RPA the land changes',
 'wait for rpa to process the land changes': 'Wait for the RPA to update the land',
 'luke reviews and submits on rural payments': 'Review and submit on Rural Payments',
 'luke submits application': 'Review and submit on Rural Payments',
 'luke submits the sfi application': 'Review and submit on Rural Payments',
 'luke submits the fetf application': 'Review and submit on Rural Payments',
 'luke submits': 'Review and submit on Rural Payments',
 'check items against current capital grants rules and payment rates': 'Request the SBI, field numbers, item list and photos from the client',
 'request sbi, field numbers, item list and photos from client': 'Request the SBI, field numbers, item list and photos from the client',
 "wait for client's information": "Wait for the client's information",
 'get 3 quotes per item (or confirm standard costs)': 'Get 3 quotes per item (or note standard costs)',
 'photograph proposed item locations': 'Photograph the proposed item locations',
 'mark items on the capital grant plan map': 'Mark the items on the Capital Grant Plan map',
 'complete the capital grant table / application': 'Complete the Capital Grant table',
 'request catchment sensitive farming support letter if needed': 'If needed: request the Catchment Sensitive Farming support letter',
 'send draft to client for approval': 'Send the draft to the client for approval',
 'wait for rpa offer': 'Wait for the RPA offer',
 'answer any rpa information request': 'Wait for the RPA offer',
 'send offer to client and get acceptance before the deadline': 'Send the offer to the client',
 'raise fee account for the application': 'Raise the fee account for the application',
 'diary works completion date and remind client': "Wait for the client's invoices, bank statements and photos of the finished works",
 'collect invoices, bank statements and photos of completed works': "Wait for the client's invoices, bank statements and photos of the finished works",
 'confirm payment received, raise claim fee account, close': 'Raise the claim fee account',
 'check land and options against current mid tier rules': 'Request the land data, existing agreements and field maps from the client',
 'request land data, existing agreements and field maps from client': 'Request the land data, existing agreements and field maps from the client',
 'draft options and payment calculation': 'Draft the options and payment calculation',
 'agree options with client': 'Wait for the client to agree the options',
 'wait for agreement offer': 'Wait for the agreement offer',
 'get client acceptance of the agreement': 'Wait for the client to accept the offer',
 'raise fee account': 'Raise the fee account',
 'diary and submit the annual revenue claim': 'Prepare and submit the annual revenue claim',
 'raise annual claim fee account': 'Raise the annual claim fee account',
 'confirm whether this is capital or mid tier and re-file the job': 'Set the service on the master: Capital or Mid Tier',
 'prepare the application': 'Prepare the application',
 'submit the claim': 'Prepare and submit the claim',
 'download land parcels and existing agreements from rural payments': 'Save the land parcels and existing agreements from Rural Payments',
 'draft sfi actions and payments in the sfi calculator': 'Draft the SFI actions and payments in the SFI calculator',
 'agree actions with client': 'Wait for the client to agree the actions',
 'diary annual declaration date': 'Prepare and submit the annual declaration',
 'prepare and submit the annual declaration / revenue claim': 'Prepare and submit the annual declaration',
 'raise annual declaration fee account': 'Raise the annual declaration fee account',
 'agree item list with client from the current fetf catalogue': 'Send the client the item list from the current FETF catalogue',
 'wait for outcome': 'Wait for the outcome',
 'send offer to client; client accepts and buys the items by the deadline': 'Send the offer to the client',
 'collect invoices, proof of payment, serial numbers and photos': "Wait for the client's invoices, proof of payment, serial numbers and photos",
 'raise fee account and close': 'Raise the fee account',
 'check eligibility against the scheme rules': 'Get quotes or costings',
 'get quotes / costings': 'Get quotes or costings',
 'get client acceptance of the offer': 'Send the offer to the client',
 'check planning history and policy for the site': 'Visit the site: measure and photograph',
 'visit site: measure and photograph': 'Visit the site: measure and photograph',
 'check constraints (pylons, mains, flood zone, listed, green belt) and request clearances': 'Request clearances for any pylons, mains or pipes',
 'commission or prepare specialist reports (bng, fra, ecology, drainage, highways)': 'If needed: commission the specialist reports (BNG, flood risk, ecology, drainage, highways)',
 'draw site location and block plans': 'Draw the site location and block plans',
 'draw elevations and floor plans': 'Draw the elevations and floor plans',
 'write the planning statement / report': 'Write the planning statement',
 'send drafts to client for approval': 'Send the drafts to the client for approval',
 'complete forms and ownership certificate / notice 1': 'Complete the forms and ownership certificate',
 'pay fee and submit via the planning portal': 'Pay the fee and submit on the Planning Portal',
 'respond to any validation request': 'Wait for the council to validate the application',
 'wait for consultation; answer officer queries': "Wait for the council's decision",
 'receive decision and advise client': 'Send the decision and advice to the client',
 'discharge conditions or lodge appeal if needed': 'Raise the fee account',
 'visit site: measure and photograph the building': 'Visit the site: measure and photograph the building',
 'draw existing and proposed plans and elevations': 'Draw the existing and proposed plans and elevations',
 'send to client for approval': 'Send the draft to the client for approval',
 'wait for 56-day determination': 'Wait for the 56-day determination',
 'gather evidence of use (photos, records, aerial images, witnesses)': 'Gather the evidence of use (photos, records, aerial images, witnesses)',
 'prepare and get the statutory declaration signed': 'Wait for the client to sign the statutory declaration',
 'wait for decision': 'Wait for the decision',
 'review conditions and list what each needs': 'Prepare the details or reports for each condition',
 'prepare details / reports for each condition': 'Prepare the details or reports for each condition',
 'review the refusal / enforcement notice and appeal deadline': 'Send the client advice on appeal or resubmission',
 'advise client on appeal or resubmission': 'Send the client advice on appeal or resubmission',
 'write and lodge the appeal statement': 'Write and submit the appeal statement',
 'attend site visit / answer the inspector': 'Wait for the appeal decision',
 'receive appeal decision and advise client': 'Send the appeal decision and advice to the client',
 "read the utility's letter and plans; advise client in writing": "Send the client advice on the utility's letter and plans",
 'check and negotiate the offer / easement terms': 'Negotiate the offer or easement terms with the utility',
 'record condition of the land before works': 'Record the condition of the land before works',
 'monitor works; log damage and issues': 'Inspect the reinstatement after works',
 'inspect reinstatement after works': 'Inspect the reinstatement after works',
 'calculate crop loss and disturbance': 'Calculate the crop loss and disturbance',
 'write and submit the statement of claim and fee account': 'Write and submit the statement of claim',
 'chase settlement': 'Wait for the utility to settle',
 'confirm payment to client and close': 'Raise the fee account',
 'advise client on the notice / consultation': 'Send the client advice on the notice or consultation',
 'negotiate and sign heads of terms': 'Negotiate and sign the heads of terms',
 'agree and sign the access licence (non-intrusive / intrusive surveys)': 'Wait for the client to sign the access licence',
 'record condition and attend surveys': 'Record the condition and attend the surveys',
 'keep timesheet and claim fees from the developer': 'Send the timesheet and claim fees from the developer',
 'review option / deed of grant redlines with solicitors': 'Review the option or deed of grant redlines with the solicitors',
 'submit compensation claim': 'Submit the compensation claim',
 'raise fee account to developer': 'Raise the fee account to the developer',
 'appraise development potential': 'Appraise the development potential',
 'submit to call for sites / local plan': 'Submit the site to the call for sites',
 'negotiate option or promotion agreement': 'Negotiate the option or promotion agreement',
 'monitor local plan progress; update client': 'Raise the fee account',
 'download title and plan from land registry': 'Download the title and plan from Land Registry',
 'research comparables and do the workings': 'Research the comparables and do the workings',
 'luke reviews and signs off (rics)': 'Sign off and issue the report',
 'issue the report': 'Sign off and issue the report',
 'do the marketing appraisal and advise on price': 'Send the client the marketing appraisal and price advice',
 'get the agency agreement signed': 'Wait for the client to sign the agency agreement',
 'get title, plans and lotting plan': 'Get the title, plans and lotting plan',
 'photograph / drone the property': 'Photograph or drone the property',
 'launch marketing (rightmove, boards, mailing list)': 'Launch the marketing on Rightmove',
 'hold viewings and report feedback': 'Send the offers to the client',
 'put offers to client': 'Send the offers to the client',
 'issue memorandum of sale and instruct solicitors': 'Issue the memorandum of sale to the solicitors',
 'chase solicitors to exchange and completion': 'Wait for the solicitors to complete',
 'raise fee account on completion': 'Raise the fee account on completion',
 'take instructions on terms': 'Agree the heads of terms',
 'send for signature': 'Send the agreement for signature',
 'file the signed agreement': 'Wait for the signed agreement',
 'do the inventory / schedule of condition': 'Do the inventory or schedule of condition',
 'protect deposit and serve notices': 'Raise the fee account',
 'diary rent review and expiry': 'Raise the fee account',
 'download title and title plan': 'Download the title and title plan',
 'draw the land registry compliant / boundary plan': 'Draw the Land Registry compliant or boundary plan',
 'issue plan to client / solicitor': 'Send the plan to the client or solicitor',
 'check the voa entry and evidence': 'Submit the check or challenge to the VOA',
 'submit check / challenge': 'Submit the check or challenge to the VOA',
 'wait for voa decision': 'Wait for the VOA decision',
 'advise client on decision': 'Send the decision and advice to the client',
 'agree instructions and terms': 'Agree the instructions and terms',
 'review documents and inspect': 'Review the documents and inspect',
 'write draft report': 'Write the draft report',
 'luke reviews and signs': 'Sign and issue the report',
 'issue report': 'Sign and issue the report',
 'attend hearing if required': 'Raise the fee account',
}

PARTY = {"client": r"client", "rpa": r"rpa|rpw|rural payments", "council": r"council", "solicitor": r"solicitor",
         "utility": r"electric|gas|water|telecom|utilit|developer|wind|network", "pins": r"pins|planning inspectorate",
         "voa": r"voa|valuation office", "buyer": r"buyer", "any": r""}
STAFF_ROLES = ("surveyor", "admin")
_PHOTO = _re.compile(r"\.(jpe?g|png|heic)$", _re.I)


def _proof(p):
    """'out client: draft' -> ('out', 'client', compiled regex); 'file: a, b+c' -> ('file', None, [['a'], ['b','c']])."""
    head, _, body = p.partition(":")
    head, body = head.strip().lower(), body.strip()
    if head == "file":
        return ("file", None, [[x.strip().lower() for x in ph.split("+") if x.strip()] for ph in body.split(",") if ph.strip()])
    if head in ("photos", "invoice"): return (head, None, None)
    kind, _, party = head.partition(" ")
    return (kind, party.strip(), _re.compile(body, _re.I))


def _party_ok(want, party):
    return _re.match(r"\s*(" + PARTY.get(want, _re.escape(want)) + ")", (party or "").lower()) is not None


def proves(proof, event, text="", party="", nth=0, step_no=0):
    """Does one event prove one proof? event: 'file' (text = file name), 'photo', 'out' / 'in' (text = subject,
    party = the timeline's who / party), 'invoice' (nth = how many invoices the job had before this one;
    step_no = how many "invoice" steps come before this step in its chain)."""
    kind, want, rx = _proof(proof)
    if kind == "file":
        nm = (text or "").lower()
        return event == "file" and not _PHOTO.search(nm) and any(all(x in nm for x in ph) for ph in rx)
    if kind == "photos": return event == "photo" or (event == "file" and bool(_PHOTO.search(text or "")))
    if kind == "invoice": return event == "invoice" and nth == step_no
    return event == kind and _party_ok(want, party) and bool(rx.search(text or ""))


def step_for(svc, event, text="", party="", nth=0):
    """The furthest step of the service this one event proves, as its index in rules_for(svc), or None."""
    hit, inv = None, 0
    for i, (task, role, proofs) in enumerate(chain(svc)):
        is_inv = "invoice" in proofs
        if any(proves(p, event, text, party, nth, inv) for p in proofs): hit = i
        if is_inv: inv += 1
    return hit


def gated(svc, reached):
    """The proven step numbers that stand: a fee account step proven by an invoice stands only once the staff step
    before it is proven too, so a part-way invoice (pre-application advice, a first stage) does not jump the job
    to its last step."""
    ch, keep = chain(svc), set(reached)
    for i in sorted(reached):
        if i < len(ch) and ch[i][2] == ["invoice"]:
            prev = next((j for j in range(i - 1, -1, -1) if ch[j][1] in STAFF_ROLES and ch[j][2] != ["invoice"]), None)
            if prev is not None and prev not in keep: keep.discard(i)
    return keep


def chain(svc):
    """Every step of a service, front steps first."""
    steps = STEPS.get(svc)
    if steps is None: return []
    return FRONT + (GRANT_PREREQ if svc.startswith("Grants") and len(steps) > 1 else []) + steps


def current_name(step, svc=None):
    """An old step name -> today's (unchanged when it is already current). With the service, a name that service's
    chain words differently is mapped to its own step."""
    name = RENAMED.get(str(step or "").strip().lower(), step)
    if svc and name not in [t for t, _, _ in chain(svc)]:
        name = SERVICE_RENAMED.get((svc, name), name)
    return name


SERVICE_RENAMED = {
 ("Planning - Discharge of conditions", "Send the decision and advice to the client"): "Send the decision to the client",
 ("Grants - Other (FTF, IFP, slurry, calf housing, BPS)", "Review and submit on Rural Payments"): "Review and submit the application",
}


def sla_rows(rows):
    """sla.tsv rows (kept outside git) with their step names brought up to date."""
    for r in rows:
        for k in ("from_task", "to_task"): r[k] = current_name(r.get(k), r.get("service"))
    return rows


def _wait(role):
    return "build" if role in STAFF_ROLES else "wait:" + role


# The shapes older readers use: T[svc] = [(task, files, email, who)], rules = [(svc, [(task, files, email, next, wait)])]
def _files(proofs): return ", ".join(p.split(":", 1)[1].strip() if p.startswith("file") else p for p in proofs if p.startswith(("file", "photos", "invoice")))
def _emails(proofs): return " | ".join(p for p in proofs if p.startswith(("out ", "in ")))
T = {svc: [(t, _files(pr), _emails(pr), role) for t, role, pr in steps] for svc, steps in STEPS.items()}
GRANTS = [k for k in STEPS if k.startswith('Grants')]
ROLE_OF = {(svc, t): role for svc in STEPS for t, role, _ in chain(svc)}   # (service, step) -> surveyor / admin / who we wait on

# A submission set holds supporting papers (precedent appeal decisions, old approvals) whose names match later tasks.
# A file in a "Submission" folder, or numbered like a submission item ("10 Appeal Decision ..."), may not move a job
# past the service's "submitted" task. Used by daily_scan.py and merge_progress.py.
SUBMISSION_ITEM = _re.compile(r"^\d{1,2}[a-z]?(?:\s*[-_.)]\s*|\s+)(?=[A-Za-z])")   # "10 Appeal Decision.pdf", "03 - Site Plan.pdf"; not "10.11.26 ..." or "2026-..."
def is_submission_file(path, name=None):
    """True for a file inside a folder named like "Submission" (any case) or named like a numbered submission item."""
    parts = (path or "").replace("\\", "/").split("/")
    name = name if name is not None else parts[-1]
    return any(_re.search(r"\bsubmissions?\b", p, _re.I) for p in parts[:-1]) or bool(SUBMISSION_ITEM.match(name or ""))
def submitted_stage_index(stage_names):
    """Index of the service's "submitted" task (the first task that says submit); with none, the task before the last."""
    for i, s in enumerate(stage_names):
        if _re.search(r"\bsubmit", s, _re.I): return i
    return max(0, len(stage_names) - 2)

rules = []
for svc in STEPS:
    ch = chain(svc)
    st = []
    for i, (task, role, proofs) in enumerate(ch):
        nxt = ch[i + 1][0] if i + 1 < len(ch) else 'Close the job'
        st.append((task, _files(proofs), _emails(proofs), nxt, _wait(role)))
    rules.append((svc, st))


def to_json(services):
    """job_rules.json for daily_scan.py: {"services": [...], "rules": {svc: [{order, stage, role, proofs, ...}]}}."""
    out = {}
    for svc in STEPS:
        ch = chain(svc)
        out[svc] = [dict(order=i, stage=t, role=role, proofs=pr, action=(ch[i + 1][0] if i + 1 < len(ch) else "Close the job"),
                         wait=_wait(role)) for i, (t, role, pr) in enumerate(ch)]
    return {"services": services, "rules": out}


if __name__ == "__main__" and __import__("os").path.basename(globals().get("__file__", "")) == "rules.py":
    # python -m register.rules: rewrite job_rules.json from the chains above. Not when merge_progress.py or build.py
    # exec() this file as their own __main__ (their __file__ is theirs), or every build would try to rewrite it.
    import json, sys
    from pathlib import Path
    p = Path(__file__).resolve().parents[1] / "job_rules.json"
    old = json.load(open(p, encoding="utf-8"))
    json.dump(to_json(old["services"]), open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("job_rules.json:", sum(len(v) for v in to_json(old["services"])["rules"].values()), "steps", file=sys.stderr)
