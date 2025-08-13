import streamlit as st
import requests
import time
from urllib.parse import urlparse


API_KEY = "S_JCKf5hL_eFroXJ61xeaQ"

SEARCH_URL = "https://api.apollo.io/api/v1/organizations/search"
ENRICH_URL = "https://api.apollo.io/api/v1/organizations/enrich"
PEOPLE_SEARCH_URL = "https://api.apollo.io/api/v1/mixed_people/search"
PERSON_ENRICH_URL = "https://api.apollo.io/api/v1/people/enrich"
ORG_URL = "https://api.apollo.io/api/v1/organizations/"

INDUSTRY_MAPPING = {
    "offices": "real estate",
    "software": "technology",
    "ecommerce": "retail",
    "sales": "marketing",
    "factory": "manufacturing",
    "shops": "retail",
    "education": "edtech",
    "doctors": "healthcare",
    "vending": "food",
    "food": "food",
    "finance": "finance",
    "bank": "finance",
    "hospital": "healthcare",
    "it": "technology"
}


def normalize_industry(industry):
    """Normalize industry input using the mapping."""
    return INDUSTRY_MAPPING.get(industry.lower().strip(), industry.strip())

@st.cache_data(show_spinner=False)
def get_org_location(org_id):
    """Get detailed location information for an organization."""
    try:
        headers = {
            "Content-Type": "application/json",
            "X-Api-Key": API_KEY
        }
        resp = requests.get(f"{ORG_URL}{org_id}", headers=headers)
        if resp.status_code == 200:
            org = resp.json().get("organization", {})
            location = org.get("location_name", "")
            if not location:
                city = org.get("city", "")
                state = org.get("state", "")
                country = org.get("country", "")
                if city and (state or country):
                    location = f"{city}, {state or country}"
            return location
    except Exception as e:
        st.error(f"Error getting org location: {e}")
    return ""

@st.cache_data(show_spinner=False)
def search_companies(industry, location):
    """Search for companies using Apollo.io API."""
    all_companies = []
    page = 1
    progress_bar = st.progress(0)
    status_text = st.empty()

    while True:
        payload = {
            "api_key": API_KEY,
            "page": page,
            "per_page": 25
        }
        if location:
            payload["organization_locations"] = [location]
        if industry:
            payload["q_organization_keywords"] = industry
            payload["q"] = industry

        try:
            headers = {
                "Content-Type": "application/json",
                "X-Api-Key": API_KEY
            }
            response = requests.post(SEARCH_URL, json=payload, headers=headers)
            
            if response.status_code != 200:
                st.error(f"API Error ({response.status_code}): {response.text}")
                break

            data = response.json()
            companies = data.get("organizations", [])
            status_text.text(f"🔧 API Page {page}: Found {len(companies)} results")
            
            if not companies:
                break

            all_companies.extend(companies)
            
            # Simple progress update
            if "pagination" in data and data["pagination"]["total_entries"]:
                progress = min(len(all_companies) / data["pagination"]["total_entries"], 1.0)
                progress_bar.progress(progress)
            else:
                 progress_bar.progress(page/10.0) # Fallback progress

            if not data.get("has_more", False) or page >= 10: # Limit to 10 pages for performance
                break

            page += 1
            time.sleep(1)

        except Exception as e:
            st.error(f"❌ Exception during company search: {str(e)}")
            break
            
    progress_bar.empty()
    status_text.empty()
    return all_companies

@st.cache_data(show_spinner=False)
def get_company_contacts(company, limit=5):
    """Get contact information for a company."""
    if not company:
        return [], []

    domain = None
    website = company.get("website_url", "")
    if isinstance(website, str):
        domain = urlparse(website).netloc.replace("www.", "")

    org_id = company.get("id")
    if not domain and not org_id:
        return [], []

    headers = {"Content-Type": "application/json", "X-Api-Key": API_KEY}
    params = {"api_key": API_KEY, "page": 1, "per_page": limit}

    if domain:
        params["q_organization_domains"] = [domain]
    elif org_id:
        params["organization_ids"] = [org_id]

    try:
        response = requests.post(PEOPLE_SEARCH_URL, headers=headers, json=params)
        if response.status_code != 200:
            return [], []

        people = response.json().get("people", [])
        all_emails, all_phones = set(), set()

        for person in people:
            email = person.get("email")
            if email and "email_not_unlocked" not in email:
                all_emails.add(email)

            for phone_obj in person.get("phone_numbers", []):
                if isinstance(phone_obj, dict):
                    phone = phone_obj.get("sanitized_number")
                    if phone:
                        all_phones.add(phone)
        
        # Fallback to company phone
        company_phone = company.get("phone")
        if not all_phones and company_phone:
            all_phones.add(company_phone)

        return list(all_emails), list(all_phones)
    except Exception as e:
        st.warning(f"Could not retrieve contacts: {e}")
        return [], []

@st.cache_data(show_spinner=False)
def enrich_company_data(company):
    """Enrich company data with more details."""
    if not company:
        return company

    try:
        headers = {"Content-Type": "application/json", "X-Api-Key": API_KEY}
        domain = urlparse(company.get("website_url", "")).netloc.replace("www.", "")
        org_id = company.get("id")

        if org_id and not company.get("location"):
             location = get_org_location(org_id)
             if location:
                 company["location"] = location

        if domain:
            payload = {"api_key": API_KEY, "domain": domain}
            response = requests.post(ENRICH_URL, json=payload, headers=headers)
            if response.status_code == 200:
                enriched = response.json().get("organization", {})
                company["phone"] = company.get("phone") or enriched.get("phone")
                if not company.get("location"):
                    city = enriched.get("city", "")
                    state = enriched.get("state", "")
                    country = enriched.get("country", "")
                    if city and (state or country):
                        company["location"] = f"{city}, {state or country}"
        return company
    except Exception as e:
        st.warning(f"Could not enrich company data: {e}")
        return company

# --- Streamlit UI ---

st.set_page_config(page_title="Company Lead Generator", layout="wide")

st.title("🚀 Company Lead Generator")
st.markdown("Find companies and contact information using the Apollo.io API.")

# --- Input Form ---
with st.form("search_form"):
    col1, col2, col3 = st.columns(3)
    with col1:
        product = st.text_input("🔍 Enter your product (optional)")
    with col2:
        raw_industry = st.text_input("🏭 Enter Industry Type", placeholder="e.g., software, healthcare, retail")
    with col3:
        location = st.text_input("📍 Enter Location", placeholder="e.g., San Francisco, Germany")

    submitted = st.form_submit_button("Search Companies", type="primary")


# --- Main Logic ---
if submitted:
    if not raw_industry and not location:
        st.error("Please enter at least an industry or a location.")
    else:
        industry = normalize_industry(raw_industry)
        search_query_display = f"Searching for companies in **'{industry}'** at **'{location}'**..."
        if not location:
            search_query_display = f"Searching for companies in **'{industry}'**..."
        if not industry:
             search_query_display = f"Searching for companies at **'{location}'**..."

        st.info(search_query_display)
        
        with st.spinner("Fetching data from Apollo.io... This may take a moment."):
            companies = search_companies(industry, location)

        # Retry logic if initial search fails
        if not companies and industry:
            st.warning("No companies found with industry filter. Retrying with location only...")
            with st.spinner("Retrying search..."):
                companies = search_companies("", location)

        if not companies:
            st.error("❌ No companies found for the given criteria.")
        else:
            st.success(f"✅ Found {len(companies)} companies.")
            
            # Display results
            for i, company in enumerate(companies, start=1):
                with st.spinner(f"Enriching data for {company.get('name', 'N/A')}..."):
                    enriched_company = enrich_company_data(company)
                    all_emails, all_phones = get_company_contacts(enriched_company)

                name = enriched_company.get("name", "N/A")
                website = enriched_company.get("website_url", "")
                address = enriched_company.get("location", "Not Available")
                
                # If no phone from contacts, use the company phone
                if not all_phones and enriched_company.get("phone"):
                    all_phones.append(enriched_company.get("phone"))
                
                with st.expander(f"**{i}. {name}**", expanded=i==1):
                    st.markdown(f"**🏢 Company Name:** {name}")
                    st.markdown(f"**📍 Address:** {address}")
                    if website:
                        st.markdown(f'**🌐 Website:** [{website}]({website})')
                    else:
                        st.markdown("**🌐 Website:** Not Available")
                    
                    st.markdown(f"**📞 Phone Numbers:** `{', '.join(all_phones) if all_phones else 'None'}`")
                    st.markdown(f"**📧 Emails:** `{', '.join(all_emails) if all_emails else 'None'}`")