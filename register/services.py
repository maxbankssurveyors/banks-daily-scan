import re
# Standard service list, grounded in what Banks actually bills for (893 invoices) + monday job types + website
SERVICES=[
 ('Grants - Countryside Stewardship Capital', r'capital (grant|claim|application)|cs capital|cg2\d|capital grants?'),
 ('Grants - Countryside Stewardship Mid Tier', r'mid[- ]?tier|revenue claim|cs revenue|cs / mid tier'),
 ('Grants - SFI', r'\bsfi\b|sustainable farming'),
 ('Grants - Countryside Stewardship (type not stated)', r'countryside stewardship|\bcss\b|\bcsf\b|catchment sensitive'),
 ('Grants - FETF', r'fetf|farming equipment'),
 ('Grants - Other (FTF, IFP, slurry, calf housing, BPS)', r'lump sum exit|delinked|hedgerow|transformation fund|ftf|improving farm productivity|slurry infrastructure|calf housing|basic payment|\bbps\b|resilience fund|ewco|woodland|other grant|grant'),
 ('Utilities & compensation - Offshore wind / transmission', r'morgan|morecambe|east irish|offshore|transmission project'),
 ('Utilities & compensation - Gas, electric, water, telecoms', r'manweb|northern powergrid|powergrid|openreach|redrow.*claim|claim.*redrow|cadent|national gas|national grid|enwl|electricity|united utilities|\buu\b|water|pylon|wayleave|easement|compensation|telecom|mast|ee ltd|utilities'),
 ('Planning - Prior approval / Class Q', r'prior approval|class q|notification'),
 ('Planning - Lawful development (CLEUD)', r'cleud|certificate of lawful|lawfulness'),
 ('Planning - Discharge of conditions', r'discharge of condition'),
 ('Planning - Appeal / enforcement', r'appeal|enforcement'),
 ('Planning - Application / advice', r'class [a-z]\b|non[- ]material amendment|variation of condition|removal of condition|hmmp|habitat management|bng|biodiversity|waste exemption|planning|permission in principle|\bpip\b|pre-?app|change of use|retrospective'),
 ('Development / promotion', r'battery storage|\bbess\b|solar farm|call for sites|promotion|option agreement|development'),
 ('Rates & council tax (early)', r'business rates|council tax'),
 ('Valuation', r'valuation|red book|rebuild cost|probate'),
 ('Agency - sale / letting', r'acquisition|market(ing)? appraisal|sale of|agency|particulars|for sale|memorandum of sale|letting of|rent tender'),
 ('Landlord & tenant', r'rental|tenancy|\bfbt\b|\bast\b|licence agreement|grazing|lease|landlord|tenant|inventory'),
 ('Boundaries & Land Registry plans', r'sale plan|boundary|land registry|compliant plan|title plan'),
 ('Rates & council tax', r'rates|council tax|valuation office|voa'),
 ('Expert witness', r'expert witness'),
]
def classify(*texts):
    # first text (folder name) is tried on its own first
    for t0 in texts[:1]:
        if t0:
            for name,pat in SERVICES:
                if re.search(pat,t0.lower()): return name.replace(' (early)','')
    return _classify_all(*texts)
def _classify_all(*texts):
    t=' '.join(x for x in texts if x).lower()
    for name,pat in SERVICES:
        if re.search(pat,t): return name.replace(' (early)','')
    return None
