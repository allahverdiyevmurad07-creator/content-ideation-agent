import os
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

# YouTube
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

# Apify. A second account's token (APIFY_API_TOKEN_2 in .env) is used when the first one
# hits its monthly limit. Leave it out of .env if there is no second account.
APIFY_API_TOKEN = os.getenv("APIFY_API_TOKEN")
APIFY_API_TOKEN_2 = os.getenv("APIFY_API_TOKEN_2")

# Gmail
GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")

# Google Docs/Drive
GOOGLE_DOC_ID = os.getenv("GOOGLE_DOC_ID")
GOOGLE_CREDENTIALS_PATH = os.getenv("GOOGLE_CREDENTIALS_PATH")
GOOGLE_TOKEN_PATH = os.getenv("GOOGLE_TOKEN_PATH")

# Claude
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

# Airtable
AIRTABLE_API_TOKEN = os.getenv("AIRTABLE_API_TOKEN")
AIRTABLE_BASE_ID = os.getenv("AIRTABLE_BASE_ID")
AIRTABLE_TABLE_NAME = os.getenv("AIRTABLE_TABLE_NAME")

# Output
DATA_DIR = os.getenv("DATA_DIR", os.path.join(os.path.dirname(__file__), "data"))

# How many ideas each (bi-weekly) run produces. Murad asked for 30-35 high-quality ideas (2026-10-15).
IDEA_COUNT = int(os.getenv("IDEA_COUNT_OVERRIDE") or 32)   # override for one-off runs: main.py --ideas N

# Instagram creators scraped every run by direct profile link (2026-10-15).
# Grouped by why they're here; keep in sync with ~/.claude/skills/creator-scan/references/creators.md.
IG_CREATORS = [
    # Core: closest to Murad's formats
    "celiaonpsychology", "noteswnat", "russisbuilding", "var.aunevik", "angus.sewell",
    "minolee.mp4", "nicktarmo", "bitterbuilds", "pelayo_gp", "zauey.talks", "it.iss.joao",
    "austingeorgas", "nat.lucyy",
    # Trusted minds with real businesses (tactics, psychology)
    "hormozi", "codiesanchez", "jefferson_fisher",
    # Watch list: packaging, delivery and format ideas
    "diewithoutregretss", "jettfranzen", "josh.czuba", "steveofallstreets", "getbetterwithbooks",
    "bi.johnathan", "conor.talks", "mnnercy", "kallawaymarketing", "genzbestie", "wiseforyourage",
    "joeysdayinthelifee", "kelcapital",
    # Benchmark: his exact topic aimed at marketers
    "psychologyofads",
    # Packaging reference (2026-11-04; One Move itself was retired 2026-11-15): named tricks, green screen, ~60 s
    "moneymindnews",
    # 2026-11-15 lineup: "what I would do" on famous brands (What I'd Fix), a small account that sells one service
    # through funnel breakdowns, and app-growth breakdowns
    "zackhonarvar", "kailodebiz", "agenticmatt",
]
# Discovery pool (2026-10-15, Murad: "search a bit more broadly if it gives better results"). Each run also scrapes
# IG_DISCOVERY_PER_RUN accounts from this pool, rotating, so the whole pool is covered every few runs without cost spikes.
# All handles checked to exist on 2026-10-15.
IG_DISCOVERY_POOL = [
    # Interview/podcast accounts with trusted guests (Trusted Minds material)
    "thediaryofaceopodcast", "chriswillx", "myfirstmilpod", "farnamstreet",
    # Psychology / persuasion / behaviour writers
    "nireyal", "charlesduhigg", "robertgreeneofficial", "davidepstein", "morganhousel", "arthurcbrooks",
    "tjpower", "askvinh", "storytelling_in_business", "cocktailpartyeconomicsevie",
    # Business builders with real results (tactics, offers, positioning)
    "leilahormozi", "thesamparr", "danmartell", "thechrisdo", "donaldmiller", "danielpriestley",
    "sahilbloom", "thejustinwelsh", "matthgray", "johnnyymau",
    # Creators/writers on content and audience (packaging, not models)
    "nicolascole77", "dickiebush", "briarcochran", "calebralston", "sam.gaudet",
]
IG_DISCOVERY_PER_RUN = 10
IG_OWN_ACCOUNT = "1muradallahverdiyev"   # his own reels, to learn what works for him
IG_POSTS_PER_CREATOR = 30                 # ~42 profiles x 30 = ~1,260 results, about $1.90 a run at Apify's listed price

# YouTube seed channels: trusted people with real businesses (searched by name, YouTube API is free)
SEED_CREATORS = ["Alex Hormozi", "Codie Sanchez", "Chris Williamson", "Rory Sutherland",
                 "The Diary Of A CEO", "My First Million"]

# Research queries: used for YouTube search only (Instagram hashtag search and TikTok were removed 2026-10-15).
SEARCH_QUERIES = [
    "consumer psychology",
    "marketing psychology",
    "persuasion",
    "sales psychology",
    "behavioral economics",
    "cognitive bias",
    "pricing psychology",
    "brand strategy",
    "why we buy psychology",
    "Influence Cialdini explained",
    "Thinking Fast and Slow explained",
    "how to get your first customers",
    "dark patterns in apps",
    "why this ad worked",
    "genius marketing strategy",
    "how this startup got its first customers",
    "viral marketing campaign case study",
    "building with AI without coding",
    # 2026-11-15: journeys for What I'd Fix
    "hard to cancel subscription",
    "hidden fees at checkout",
    "worst checkout experience",
]

# Content identity (used as editorial filter)
CONTENT_IDENTITY = {
    "niche": "Content with one job: bring buyers for his service 'one leak, fixed' (he goes through a small business as a customer, shows the page where he would leave, sends it to the company and builds the fix in 7 days). English Instagram opens doors and collects proof; the Azerbaijani account builds the audience.",
    "lens": "A customer and an operator, never a narrator or an expert: he walks the journey himself, says what he would fix, takes one side on job and money questions, and shows his own numbers.",
    "content_split": "Lineup agreed 2026-11-15: the agent writes about 45% One Side (Azerbaijani account, written in English; about 1 in 4 buyer-side), 40% What I'd Fix (English, famous brands, the Seven Days series) and 15% Animated Reel (extra slot, at most one a week). Would I Buy It?, They Replied, They Didn't Ask Me and Comment Reply are made separately from his list and from real events.",
    "voice": "Simple, direct, curious, honest about being a learner. Full spoken sentences. Never invents numbers or claims expertise he doesn't have.",
    "topic_tags": [
        "One Side",
        "What I'd Fix",
        "Animated Reel",
        "Would I Buy It",
    ],
}
