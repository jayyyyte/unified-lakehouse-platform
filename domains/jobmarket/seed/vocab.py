"""Vocabulary for synthetic job postings, one neighbourhood per role family.

Same reason as tools/seed/vocab.py: retrieval can only be judged if the text means something.
Five pairs of families share words but not work, so that a query can be answered wrongly:
Data Engineering / Data Center Operations, Information Security / Physical Security, Quality
Assurance Testing / Manufacturing Quality Control, UX Design / Interior Design, and Account
Management / Accounting. Several families also use titles that share no word with each other.

The family name is the label of a posting. It is stored beside the text and never embedded.
"""

# family: titles, what the person does, what they work with, where
FAMILIES = {
    "Data Engineering": dict(
        titles=["Data Engineer", "ETL Developer", "Data Pipeline Engineer"],
        tasks=["build batch and streaming data pipelines", "model tables in the data warehouse",
               "keep nightly data loads reliable", "move operational data into the lakehouse",
               "tune slow Spark jobs", "define data contracts with source teams"],
        skills=["Apache Spark", "Kafka", "Airflow", "dbt", "Python", "SQL", "Apache Iceberg", "Snowflake"],
        settings=["in a central data platform team", "next to the analysts who use the tables", "on a cloud lakehouse"]),
    "Data Center Operations": dict(
        titles=["Data Center Engineer", "Data Center Technician", "Critical Facilities Engineer"],
        tasks=["rack and cable servers", "monitor power and cooling in the server halls", "replace failed disks and power supplies",
               "test backup generators", "escort vendors on the data hall floor", "plan rack space and electrical load"],
        skills=["UPS systems", "chilled water cooling", "structured cabling", "server hardware", "PDU load balancing",
                "generator testing", "hot and cold aisle containment"],
        settings=["on a rotating shift at a colocation site", "in a hyperscale facility", "across two server halls"]),
    "Data Science": dict(
        titles=["Data Scientist", "Applied Statistician", "Experimentation Scientist"],
        tasks=["design A/B tests and read the results", "forecast demand with statistical models", "estimate causal effects of new features",
               "segment customers from behavioural data", "explain uncertainty to decision makers", "explore messy data for new questions"],
        skills=["causal inference", "regression modelling", "R", "Python notebooks", "Bayesian statistics", "hypothesis testing",
                "time series forecasting"],
        settings=["with product and marketing teams", "in a small research group", "for the pricing department"]),
    "Business Intelligence": dict(
        titles=["BI Analyst", "Reporting Analyst", "Dashboard Developer"],
        tasks=["build dashboards for executives", "define company KPIs", "automate the weekly sales report",
               "answer ad hoc reporting questions", "train managers to read their numbers", "clean up duplicated reports"],
        skills=["Power BI", "Tableau", "Looker", "Excel", "DAX", "SQL queries", "metric definitions"],
        settings=["with finance and sales leaders", "for regional managers", "in the reporting office"]),
    "Machine Learning Engineering": dict(
        titles=["Machine Learning Engineer", "MLOps Engineer", "Deep Learning Engineer"],
        tasks=["train and deploy neural networks", "serve models behind low-latency endpoints", "monitor model drift in production",
               "fine-tune language models", "build feature stores for training", "cut GPU training cost"],
        skills=["PyTorch", "TensorFlow", "model serving", "GPU clusters", "MLflow", "transformer models", "vector search"],
        settings=["in the recommendation team", "in a computer vision group", "on an inference platform"]),
    "Backend Development": dict(
        titles=["Backend Developer", "Java Developer", "API Engineer"],
        tasks=["design REST and gRPC services", "split a monolith into microservices", "write business logic for the checkout service",
               "optimise database transactions", "review server-side code", "handle payment callbacks safely"],
        skills=["Java", "Spring Boot", "Go", "PostgreSQL", "Redis", "gRPC", "message queues", "Node.js"],
        settings=["in a payments squad", "on a high-traffic booking system", "with a team of server-side developers"]),
    "Frontend Development": dict(
        titles=["Frontend Developer", "React Developer", "Web UI Engineer"],
        tasks=["build accessible web pages", "maintain a shared component library", "speed up page load in the browser",
               "turn mockups into responsive layouts", "manage client-side state", "test the interface across browsers"],
        skills=["React", "TypeScript", "CSS", "Vue", "HTML", "webpack", "browser performance tools"],
        settings=["on a customer-facing website", "in a storefront team", "for an online booking page"]),
    "Mobile Development": dict(
        titles=["Mobile Developer", "Android Developer", "iOS Engineer"],
        tasks=["ship phone apps to the app stores", "add offline mode to a mobile app", "handle push notifications",
               "reduce app crashes on older phones", "build smooth touch gestures", "integrate the camera and GPS"],
        skills=["Kotlin", "Swift", "Flutter", "React Native", "Jetpack Compose", "SwiftUI", "app store releases"],
        settings=["on a banking app", "for a delivery drivers' app", "in a small app team"]),
    "Site Reliability": dict(
        titles=["Site Reliability Engineer", "Production Engineer", "DevOps Engineer"],
        tasks=["keep services available around the clock", "lead incident response and postmortems", "automate deployments",
               "set error budgets with product teams", "scale Kubernetes clusters", "reduce noisy alerts for on-call staff"],
        skills=["Kubernetes", "Terraform", "Prometheus", "Linux", "CI/CD pipelines", "observability", "on-call rotation"],
        settings=["for a global cloud service", "in an infrastructure team", "with a follow-the-sun on-call schedule"]),
    "Information Security": dict(
        titles=["Security Engineer", "Security Analyst", "Penetration Tester"],
        tasks=["hunt for intrusions in network logs", "run penetration tests on web applications", "triage vulnerability reports",
               "respond to phishing and malware incidents", "review code for security flaws", "manage access keys and encryption"],
        skills=["SIEM tooling", "threat modelling", "OWASP", "incident forensics", "identity management", "cryptography",
                "vulnerability scanning"],
        settings=["in a security operations center", "with cloud engineering teams", "for a bank's cyber defence group"]),
    "Physical Security": dict(
        titles=["Security Officer", "Site Security Supervisor", "Security Guard"],
        tasks=["patrol buildings and parking areas", "check visitor badges at the gate", "watch surveillance cameras",
               "respond to alarms and trespassing", "write shift reports", "control crowds at events"],
        skills=["CCTV monitoring", "access badges", "first aid", "two-way radio", "conflict de-escalation", "patrol logs"],
        settings=["on night shifts at an office campus", "at a shopping mall", "at a warehouse gate"]),
    "Quality Assurance Testing": dict(
        titles=["QA Engineer", "Test Automation Engineer", "Software Tester"],
        tasks=["automate regression tests for web applications", "write test cases for new software features", "reproduce and report bugs",
               "run load tests before a release", "keep the test suite stable", "review release quality with developers"],
        skills=["Selenium", "Playwright", "Cypress", "API testing", "bug tracking", "test plans", "JMeter"],
        settings=["in an agile software team", "for a mobile banking release", "with developers in every sprint"]),
    "Manufacturing Quality Control": dict(
        titles=["Quality Engineer", "Quality Control Inspector", "Production Quality Technician"],
        tasks=["inspect parts on the assembly line", "measure machined components against drawings", "investigate defective batches",
               "audit suppliers of raw material", "calibrate gauges", "reduce scrap on the factory floor"],
        skills=["calipers and micrometers", "ISO 9001", "Six Sigma", "statistical process control", "coordinate measuring machines",
                "root cause analysis"],
        settings=["in an automotive parts plant", "on a food packaging line", "at a metal stamping factory"]),
    "Embedded Systems": dict(
        titles=["Embedded Software Engineer", "Firmware Engineer", "Microcontroller Programmer"],
        tasks=["write firmware for microcontrollers", "bring up new circuit boards", "debug timing with an oscilloscope",
               "write device drivers", "reduce power use in battery devices", "update devices over the air"],
        skills=["C", "ARM Cortex", "FreeRTOS", "SPI and I2C", "embedded Linux", "JTAG debugging", "CAN bus"],
        settings=["for medical devices", "on automotive control units", "in a sensor lab"]),
    "Network Engineering": dict(
        titles=["Network Engineer", "Network Administrator", "Routing and Switching Specialist"],
        tasks=["configure routers and switches", "troubleshoot office connectivity", "roll out branch VPNs", "plan IP addressing",
               "upgrade wireless access points", "manage firewall rules"],
        skills=["BGP", "OSPF", "Cisco switches", "SD-WAN", "VLANs", "Wi-Fi design", "packet capture"],
        settings=["across forty branch offices", "for an internet provider", "on a university campus network"]),
    "UX Design": dict(
        titles=["UX Designer", "Product Designer", "Interaction Designer"],
        tasks=["sketch wireframes and prototypes", "interview users about an app", "run usability tests", "map user journeys",
               "maintain a design system for screens", "simplify a confusing sign-up flow"],
        skills=["Figma", "user research", "prototyping", "information architecture", "design systems", "usability testing"],
        settings=["with product managers and developers", "on a health app", "in a digital design studio"]),
    "Interior Design": dict(
        titles=["Interior Designer", "Space Planner", "Interior Decorator"],
        tasks=["plan room layouts and lighting", "choose furniture, fabric and paint", "draw floor plans for clients",
               "visit homes and offices during renovation", "prepare material sample boards", "manage furniture orders"],
        skills=["AutoCAD floor plans", "SketchUp", "colour palettes", "lighting plans", "furniture sourcing", "building materials"],
        settings=["for hotels and restaurants", "in a residential studio", "on office renovation projects"]),
    "Technical Writing": dict(
        titles=["Technical Writer", "Documentation Specialist", "API Documentation Writer"],
        tasks=["write user manuals", "document programming interfaces", "edit release notes", "organise a help center",
               "interview engineers and explain their work", "remove outdated articles"],
        skills=["Markdown", "docs-as-code", "style guides", "clear English", "diagram tools", "content structure"],
        settings=["for a developer tools company", "in a documentation team", "with support and engineering staff"]),
    "Customer Support": dict(
        titles=["Customer Support Agent", "Help Desk Specialist", "Call Center Representative"],
        tasks=["answer customer calls and chats", "resolve billing complaints", "log and escalate tickets",
               "guide callers through password resets", "handle refunds politely", "follow up on open cases"],
        skills=["Zendesk", "live chat", "ticket queues", "phone etiquette", "patience under pressure", "knowledge base search"],
        settings=["in an evening shift contact center", "for an online shop", "from home with a headset"]),
    "Account Management": dict(
        titles=["Account Manager", "Key Account Executive", "Client Partner"],
        tasks=["renew contracts with existing clients", "grow revenue from key customers", "present quarterly business reviews",
               "negotiate commercial terms", "visit clients and solve their concerns", "find upsell opportunities"],
        skills=["Salesforce", "negotiation", "client relationships", "sales forecasting", "contract renewals", "presentations"],
        settings=["with a portfolio of thirty clients", "in the commercial team", "covering the northern region"]),
    "Accounting": dict(
        titles=["Accountant", "Accounts Payable Clerk", "Bookkeeper"],
        tasks=["close the books every month", "reconcile bank statements", "process supplier invoices", "prepare tax filings",
               "record journal entries", "support the annual audit"],
        skills=["general ledger", "IFRS", "QuickBooks", "SAP finance", "VAT returns", "accruals", "balance sheets"],
        settings=["in the finance department", "for a retail chain", "at an audit-ready company"]),
    "Nursing": dict(
        titles=["Registered Nurse", "Ward Nurse", "Clinical Care Nurse"],
        tasks=["care for patients after surgery", "give medication and record vital signs", "support doctors on ward rounds",
               "comfort patients and their families", "dress wounds", "hand over patients between shifts"],
        skills=["patient assessment", "intravenous therapy", "infection control", "electronic health records", "life support",
                "wound care"],
        settings=["in an intensive care unit", "at a children's hospital", "in a community clinic"]),
    "Warehouse Logistics": dict(
        titles=["Warehouse Associate", "Forklift Operator", "Inventory Coordinator"],
        tasks=["pick and pack customer orders", "load trucks with a forklift", "count stock and fix differences",
               "receive pallets at the dock", "label outgoing parcels", "organise shelves for fast picking"],
        skills=["forklift licence", "barcode scanners", "warehouse management system", "manual handling", "cycle counting",
                "pallet jacks"],
        settings=["in a refrigerated warehouse", "at a parcel hub", "on early morning shifts"]),
    "Civil Engineering": dict(
        titles=["Civil Engineer", "Structural Engineer", "Site Engineer"],
        tasks=["design bridges and retaining walls", "supervise concrete works", "calculate structural loads", "survey road alignments",
               "check drainage plans", "coordinate contractors on a construction site"],
        skills=["AutoCAD Civil 3D", "reinforced concrete", "soil testing", "structural analysis", "building codes", "surveying"],
        settings=["on a highway project", "for a housing development", "at a dam construction site"]),
}

SENIORITY = {"Junior": 0.7, "Mid": 1.0, "Senior": 1.4, "Lead": 1.7}
LOCATIONS = ["Berlin", "Singapore", "Austin", "Toronto", "Dublin", "Sydney", "Remote", "London", "Hanoi", "Warsaw"]
OPENINGS = ["We are looking for a {title} to {a} and {b}.", "As a {title} you will {a} and {b}.",
            "Your main job is to {a}. You will also {b}.", "Join us as a {title}: {a}, and {b}.",
            "This {title} role is about one thing: {a}. In a normal week you also {b}."]
TOOLING = ["You know {x}, {y} and {z}.", "Daily tools include {x}, {y} and {z}.", "Experience with {x} and {y} is required; knowing {z} is a plus.",
           "We expect solid knowledge of {x}, {y} and {z}."]
CLOSINGS = ["You will work {place}.", "This job is {place}."]

# Company names say nothing about the work, because the name is part of the embedded text.
NAME_A = ["Halden", "Merrow", "Ostrava", "Calder", "Vintner", "Larkspur", "Quill", "Tamsin", "Brackley", "Norrland", "Ashdown"]
NAME_B = ["Group", "Holdings", "Partners", "Collective", "and Sons", "International", "Works", "Company", "Union", "Ventures"]
AGENCY = ["Fairlane", "Copperfield", "Bluegate", "Westmark", "Ridgeway", "Sandpiper", "Oakhurst", "Kestrel", "Millbrook", "Penrose"]
INDUSTRIES = ["Finance", "Retail", "Healthcare", "Manufacturing", "Software", "Logistics", "Hospitality", "Construction", "Education"]
