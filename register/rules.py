# Task chains per service. Each task: (task, done-when file patterns, done-when email signal, who acts)
# who: us / client / Luke / RPA / council / utility / solicitor / buyer / PINS / VOA / court
# The 'next action' shown on a job = the task after the last one with evidence.
FRONT = [
 ("Log enquiry and call / email the client back", "", "client: first contact", "us"),
 ("Send fee proposal and terms of engagement", "*Terms*, *Conditions of Engagement*, *Fee Proposal*, *TOB*", "out: terms", "us"),
 ("Chase signed terms", "*Signed TOB*, *Signed Terms*, *Signed Conditions*", "client: signed", "client"),
 ("Issue C-ref and create job folder", "", "", "us"),
]
GRANT_PREREQ = [
 ("Check client's Rural Payments account: SBI, agent permissions for Banks", "*Permissions*, *SBI*", "", "us"),
 ("If needed: get the land registered at Land Registry (first registration)", "*First Registration*, *Official Copy*, *FR1*", "Land Registry", "Land Registry"),
 ("If needed: update land with the RPA (land cover, field boundaries, add land to SBI)", "*Land Change*, *Land Cover*, *RLE1*, *Land Parcel*", "RPA: land change", "us"),
 ("Wait for RPA to process the land changes", "", "RPA: land updated", "RPA"),
]
T = {
'Grants - Countryside Stewardship Capital': [
 ("Check items against current Capital Grants rules and payment rates", "*Eligibility*, *Checklist*", "", "us"),
 ("Request SBI, field numbers, item list and photos from client", "", "out: info request", "us"),
 ("Wait for client's information", "", "client: info", "client"),
 ("Get 3 quotes per item (or confirm standard costs)", "*Quote*", "", "us"),
 ("Photograph proposed item locations", "photos", "", "us"),
 ("Mark items on the Capital Grant Plan map", "*Capital Grant Plan*, *Grant Plan*", "", "us"),
 ("Complete the Capital Grant table / application", "*Capital Grant Table*, *Application*", "", "us"),
 ("Request Catchment Sensitive Farming support letter if needed", "*CSF*", "", "us"),
 ("Send draft to client for approval", "", "out: draft", "us"),
 ("Luke reviews and submits on Rural Payments", "*Application Summary*, *Submitted*", "RPA: acknowledgement", "Luke"),
 ("Wait for RPA offer", "", "", "RPA"),
 ("Answer any RPA information request", "", "RPA: query", "us"),
 ("Send offer to client and get acceptance before the deadline", "*Agreement Document*, *Agreement*, *Offer*", "RPA: agreement offer", "client"),
 ("Raise fee account for the application", "fee account", "", "us"),
 ("Diary works completion date and remind client", "", "", "us"),
 ("Collect invoices, bank statements and photos of completed works", "*Receipt*, *Bank Statement*", "", "client"),
 ("Prepare and submit the claim", "*Claim*", "RPA: claim received", "us"),
 ("Confirm payment received, raise claim fee account, close", "*Remittance*, *Paid*", "RPA: payment", "us"),
],
'Grants - Countryside Stewardship Mid Tier': [
 ("Check land and options against current Mid Tier rules", "*Eligibility*, *Options*", "", "us"),
 ("Request land data, existing agreements and field maps from client", "", "out: info request", "us"),
 ("Wait for client's information", "", "client: info", "client"),
 ("Draft options and payment calculation", "*Mid Tier*, *Calculator*", "", "us"),
 ("Agree options with client", "", "client: approve", "client"),
 ("Luke submits application", "*Application*, *Submitted*", "RPA: acknowledgement", "Luke"),
 ("Wait for agreement offer", "", "", "RPA"),
 ("Get client acceptance of the agreement", "*Agreement*", "RPA: offer", "client"),
 ("Raise fee account", "fee account", "", "us"),
 ("Diary and submit the annual revenue claim", "*Revenue Claim*", "RPA: claim", "us"),
 ("Raise annual claim fee account", "fee account", "", "us"),
],
'Grants - Countryside Stewardship (type not stated)': [
 ("Confirm whether this is Capital or Mid Tier and re-file the job", "", "", "us"),
 ("Prepare the application", "*Application*, *Plan*, *CSF*", "", "us"),
 ("Luke submits", "*Submitted*", "RPA: acknowledgement", "Luke"),
 ("Get client acceptance of the agreement", "*Agreement*", "RPA: offer", "client"),
 ("Submit the claim", "*Claim*", "RPA: claim", "us"),
 ("Raise fee account", "fee account", "", "us"),
],
'Grants - SFI': [
 ("Download land parcels and existing agreements from Rural Payments", "*Land*, *Parcel*", "", "us"),
 ("Draft SFI actions and payments in the SFI calculator", "*SFI Calculator*, *Calculator*", "", "us"),
 ("Agree actions with client", "", "client: approve", "client"),
 ("Luke submits the SFI application", "*Application*, *Submitted*", "RPA: acknowledgement", "Luke"),
 ("Wait for agreement offer", "", "", "RPA"),
 ("Get client acceptance of the agreement", "*Agreement*", "RPA: offer", "client"),
 ("Raise fee account", "fee account", "", "us"),
 ("Diary annual declaration date", "", "", "us"),
 ("Prepare and submit the annual declaration / revenue claim", "*Annual Declaration*, *Revenue Claim*", "RPA", "us"),
 ("Raise annual declaration fee account", "fee account", "", "us"),
],
'Grants - FETF': [
 ("Agree item list with client from the current FETF catalogue", "*Item*, *FETF*", "", "client"),
 ("Get quotes for each item", "*Quote*", "", "us"),
 ("Luke submits the FETF application", "*Application*, *Submitted*", "RPA: acknowledgement", "Luke"),
 ("Wait for outcome", "", "", "RPA"),
 ("Send offer to client; client accepts and buys the items by the deadline", "*Agreement*, *Offer*", "RPA: offer", "client"),
 ("Collect invoices, proof of payment, serial numbers and photos", "*Invoice*, photos", "", "client"),
 ("Submit the claim", "*Claim*", "RPA: claim", "us"),
 ("Raise fee account and close", "fee account", "", "us"),
],
'Grants - Other (FTF, IFP, slurry, calf housing, BPS)': [
 ("Check eligibility against the scheme rules", "*Eligibility*, *Checklist*", "", "us"),
 ("Get quotes / costings", "*Quote*, *Budget*", "", "us"),
 ("Prepare the application", "*Application*", "", "us"),
 ("Luke submits", "*Submitted*", "funder: acknowledgement", "Luke"),
 ("Wait for outcome", "", "", "RPA"),
 ("Get client acceptance of the offer", "*Agreement*, *Offer*", "funder: offer", "client"),
 ("Submit the claim", "*Claim*", "", "us"),
 ("Raise fee account and close", "fee account", "", "us"),
],
'Planning - Application / advice': [
 ("Check planning history and policy for the site", "*Planning History*, *Planning Policy*, *Green Belt*", "", "us"),
 ("Visit site: measure and photograph", "photos, *Floor Area*, *Measure*", "", "us"),
 ("Check constraints (pylons, mains, flood zone, listed, green belt) and request clearances", "*Constraint*, *Flood*", "utility: clearance", "us"),
 ("Commission or prepare specialist reports (BNG, FRA, ecology, drainage, highways)", "*BNG*, *Biodiversity*, *FRA*, *Ecology*, *Drainage*, *Highways*", "", "us"),
 ("Draw site location and block plans", "*Site Location Plan*, *Site Plan*, *Block Plan*", "", "us"),
 ("Draw elevations and floor plans", "*Elevations*, *Floor Plan*, *Floorplan*", "", "us"),
 ("Write the planning statement / report", "*Planning Report*, *Planning Statement*, *Design*", "", "us"),
 ("Send drafts to client for approval", "*DRAFT*", "out: draft", "us"),
 ("Complete forms and ownership certificate / Notice 1", "*Notice 1*, *Application Form*, *Certificate*", "", "us"),
 ("Pay fee and submit via the Planning Portal", "*Receipt*, *Submission*", "planning portal: payment", "us"),
 ("Respond to any validation request", "", "council: validation", "council"),
 ("Wait for consultation; answer officer queries", "", "council: query", "council"),
 ("Receive decision and advise client", "*Decision*, *Approval*, *Refusal*", "council: decision", "us"),
 ("Raise fee account", "fee account", "", "us"),
 ("Discharge conditions or lodge appeal if needed", "*Discharge*, *Appeal*", "", "us"),
],
'Planning - Prior approval / Class Q': [
 ("Visit site: measure and photograph the building", "photos, *Floor Area*", "", "us"),
 ("Draw existing and proposed plans and elevations", "*Elevations*, *Floor Plan*, *Site Plan*", "", "us"),
 ("Write the prior approval report", "*Prior Approval*, *Report*", "", "us"),
 ("Send to client for approval", "*DRAFT*", "out: draft", "us"),
 ("Submit the notification and pay the fee", "*Application*, *Receipt*", "council: acknowledgement", "us"),
 ("Wait for 56-day determination", "", "", "council"),
 ("Receive decision and advise client", "*Decision*", "council: decision", "us"),
 ("Raise fee account", "fee account", "", "us"),
],
'Planning - Lawful development (CLEUD)': [
 ("Gather evidence of use (photos, records, aerial images, witnesses)", "photos, *Evidence*, *Aerial*", "", "us"),
 ("Prepare and get the statutory declaration signed", "*Statutory Declaration*", "", "client"),
 ("Write the CLEUD report", "*CLEUD*, *Report*", "", "us"),
 ("Submit the application and pay the fee", "*Application*, *Receipt*", "council: acknowledgement", "us"),
 ("Wait for decision", "", "", "council"),
 ("Receive decision and advise client", "*Decision*, *Certificate*", "council: decision", "us"),
 ("Raise fee account", "fee account", "", "us"),
],
'Planning - Discharge of conditions': [
 ("Review conditions and list what each needs", "*Conditions*", "", "us"),
 ("Prepare details / reports for each condition", "*Discharge*, *Details*", "", "us"),
 ("Submit the discharge application", "*Application*", "council: acknowledgement", "us"),
 ("Receive decision and advise client", "*Decision*", "council: decision", "us"),
 ("Raise fee account", "fee account", "", "us"),
],
'Planning - Appeal / enforcement': [
 ("Review the refusal / enforcement notice and appeal deadline", "*Refusal*, *Enforcement*, *Notice*", "council", "us"),
 ("Advise client on appeal or resubmission", "*Advice*, *Letter*", "", "us"),
 ("Write and lodge the appeal statement", "*Appeal*, *Statement of Case*", "PINS: start letter", "us"),
 ("Attend site visit / answer the Inspector", "", "PINS", "PINS"),
 ("Receive appeal decision and advise client", "*Appeal Decision*, *Decision*", "PINS: decision", "us"),
 ("Raise fee account", "fee account", "", "us"),
],
'Utilities & compensation - Gas, electric, water, telecoms': [
 ("Read the utility's letter and plans; advise client in writing", "*Letter*, *Notice*, *Advice*", "utility: approach", "us"),
 ("Check and negotiate the offer / easement terms", "*Easement*, *Wayleave*, *Heads of Terms*, *HoT*", "utility: offer", "us"),
 ("Record condition of the land before works", "*Photographic Record*, *Schedule of Condition*, photos", "", "us"),
 ("Monitor works; log damage and issues", "", "utility: works", "utility"),
 ("Inspect reinstatement after works", "*Reinstatement*", "", "us"),
 ("Calculate crop loss and disturbance", "*Crop Loss*, *Damage*, *Calculation*", "", "us"),
 ("Write and submit the statement of claim and fee account", "*Statement of Claim*, *Claim Form*", "", "us"),
 ("Chase settlement", "", "utility: settlement", "utility"),
 ("Confirm payment to client and close", "*Remittance*, *Settlement*, *Paid*", "utility: payment", "us"),
],
'Utilities & compensation - Offshore wind / transmission': [
 ("Advise client on the notice / consultation", "*Letter*, *Client Letter*, *Notice*", "developer", "us"),
 ("Write the consultation response", "*Consultation Response*", "", "us"),
 ("Negotiate and sign heads of terms", "*HoT*, *Heads of Terms*", "agents: HoTs", "us"),
 ("Agree and sign the access licence (non-intrusive / intrusive surveys)", "*Licence*, *LIC_*", "agents: licence", "client"),
 ("Record condition and attend surveys", "*Photographic Record*, photos", "", "us"),
 ("Keep timesheet and claim fees from the developer", "*Timesheet*, *Diary of Costings*", "", "us"),
 ("Review option / deed of grant redlines with solicitors", "*Option*, *Deed of Grant*, *redline*", "solicitor", "us"),
 ("Submit compensation claim", "*Compensation*, *Claim*", "", "us"),
 ("Raise fee account to developer", "fee account", "", "us"),
],
'Development / promotion': [
 ("Appraise development potential", "*Appraisal*, *Development Options*", "", "us"),
 ("Submit to call for sites / local plan", "*Call for Sites*, *Submission*", "council", "us"),
 ("Negotiate option or promotion agreement", "*Option*, *Promotion*, *Agreement*", "solicitor", "us"),
 ("Monitor local plan progress; update client", "", "council", "us"),
],
'Valuation': [
 ("Send and get signed conditions of engagement", "*Conditions of Engagement*", "client: signed", "client"),
 ("Download title and plan from Land Registry", "*Official Copy*, *Title Plan*", "", "us"),
 ("Inspect: measure and photograph", "photos, *Floor Area*, *Site Notes*", "", "us"),
 ("Research comparables and do the workings", "*Comparables*, *Workings*, *Residual*", "", "us"),
 ("Write the draft report", "*Valuation Report*.docx, *DRAFT*", "", "us"),
 ("Luke reviews and signs off (RICS)", "", "", "Luke"),
 ("Issue the report", "*Valuation Report*.pdf, *Valuation*.pdf", "out: report", "us"),
 ("Raise fee account", "fee account", "", "us"),
],
'Agency - sale / letting': [
 ("Do the marketing appraisal and advise on price", "*Marketing Appraisal*, *Market Appraisal*", "", "us"),
 ("Get the agency agreement signed", "*Agency Agreement*", "client: signed", "client"),
 ("Get title, plans and lotting plan", "*Official Copy*, *Sale Plan*, *Lotting*", "", "us"),
 ("Photograph / drone the property", "photos", "", "us"),
 ("Write the particulars", "*Particulars*, *Brochure*", "", "us"),
 ("Launch marketing (Rightmove, boards, mailing list)", "*Rightmove*", "", "us"),
 ("Hold viewings and report feedback", "", "buyer", "buyer"),
 ("Put offers to client", "*Offer*", "buyer: offer", "us"),
 ("Issue memorandum of sale and instruct solicitors", "*Memorandum of Sale*", "", "us"),
 ("Chase solicitors to exchange and completion", "", "solicitor", "solicitor"),
 ("Raise fee account on completion", "fee account", "solicitor: completion", "us"),
],
'Landlord & tenant': [
 ("Take instructions on terms", "*Heads of Terms*, *Terms*", "", "us"),
 ("Draft the agreement (FBT, AST, licence, lease)", "*Tenancy*, *FBT*, *AST*, *Licence*, *Lease*, *Grazing*", "", "us"),
 ("Send for signature", "", "out: agreement", "us"),
 ("File the signed agreement", "*Signed*", "client: signed", "client"),
 ("Do the inventory / schedule of condition", "*Inventory*, *Schedule of Condition*", "", "us"),
 ("Protect deposit and serve notices", "*Deposit*, *Notice*", "", "us"),
 ("Diary rent review and expiry", "", "", "us"),
 ("Raise fee account", "fee account", "", "us"),
],
'Boundaries & Land Registry plans': [
 ("Download title and title plan", "*Official Copy*, *Title Plan*", "", "us"),
 ("Measure on site", "photos, *Measure*", "", "us"),
 ("Draw the Land Registry compliant / boundary plan", "*Land Registry Plan*, *Boundary Plan*", "", "us"),
 ("Issue plan to client / solicitor", "", "out: plan", "us"),
 ("Raise fee account", "fee account", "", "us"),
],
'Rates & council tax': [
 ("Check the VOA entry and evidence", "*Check*, *VOA*", "", "us"),
 ("Submit check / challenge", "*Challenge*", "VOA: acknowledgement", "us"),
 ("Wait for VOA decision", "", "", "VOA"),
 ("Advise client on decision", "*Decision*", "VOA: decision", "us"),
 ("Raise fee account", "fee account", "", "us"),
],
'Expert witness': [
 ("Agree instructions and terms", "*Instruction*, *Terms*", "", "us"),
 ("Review documents and inspect", "photos, *Bundle*", "", "us"),
 ("Write draft report", "*Draft*", "", "us"),
 ("Luke reviews and signs", "", "", "Luke"),
 ("Issue report", "*Report*.pdf", "", "us"),
 ("Attend hearing if required", "", "court", "court"),
 ("Raise fee account", "fee account", "", "us"),
],
}
GRANTS = [k for k in T if k.startswith('Grants')]

# A submission set holds supporting papers (precedent appeal decisions, old approvals) whose names match later tasks.
# A file in a "Submission" folder, or numbered like a submission item ("10 Appeal Decision ..."), may not move a job
# past the service's "submitted" task. Used by daily_scan.py; merge_progress.py can call the same two functions.
import re as _re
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
def _wait(who): return 'wait:' + who if who not in ('us', 'Luke') else ('review' if who == 'Luke' else 'build')
rules = []
for svc, tasks in T.items():
    chain = FRONT + (GRANT_PREREQ if svc.startswith('Grants') else []) + tasks
    st = []
    for i, (task, files, email, who) in enumerate(chain):
        nxt = chain[i + 1][0] if i + 1 < len(chain) else 'Close the job'
        st.append((task, files, email, nxt, _wait(who)))
    rules.append((svc, st))
