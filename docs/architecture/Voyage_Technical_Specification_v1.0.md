# Voyage – Technical Specification v1.0

**Project:** Voyage – AI Travel Planner  
**Version:** 1.0 – Proposed Technical Baseline  
**Date:** November 24, 2026  
**Project Deadline:** December 8, 2026  
**Team:** 9 fourth-year Computer Engineering students, University of Craiova  
**Project Manager:** Dincă Alexia-Maria  
**Status:** Approved architecture; remaining implementation decisions proposed for approval.

---

## 1. Product Overview

Voyage is an AI-powered web application that helps users discover travel destinations, explore relevant attractions and generate personalized travel itineraries.

The application supports two primary workflows:

**Flow A – Destination Discovery**

1. The user registers and verifies their email address.
2. The user completes a mandatory onboarding questionnaire.
3. Voyage constructs a persistent travel preference profile.
4. The user specifies travel dates, total budget and number of travelers.
5. A Machine Learning regression model evaluates the 35 supported destinations.
6. Voyage displays a personalized destination ranking.
7. The user selects a destination.
8. An interactive map displays restaurants, museums, parks, landmarks and other points of interest.
9. A recommendation engine highlights the 15 most relevant POIs.
10. The user explores attractions and optionally modifies the selection.
11. Voyage generates a personalized day-by-day itinerary.
12. The user saves and manages the trip.

**Flow B – Known Destination**

The user completes the same authentication and profiling process, but directly selects one of the supported destinations. The application skips destination ranking and proceeds to the interactive POI map.

Both flows eventually use the same recommendation, itinerary generation and trip management services.

### 1.1 Product boundaries

Voyage is a recommendation and planning platform, not a booking agency.

The application does not:

- Process payments or manage payment methods.
- Book accommodation, flights, restaurants or attractions.
- Guarantee live prices or real-time availability.
- Support arbitrary destinations outside its configured PoC catalog.
- Guarantee that estimated opening hours, weather or costs will remain unchanged.

Users complete bookings and payments directly on external provider websites.

---

## 2. Technology Stack

Voyage uses a Next.js web application, a modular FastAPI backend and a PostgreSQL database hosted on Supabase. The backend serves the destination catalog, runs the recommendation model, builds itineraries and validates changes requested through the AI assistant.

| Area | Technology | Responsibility in Voyage |
|---|---|---|
| Web application | Next.js, React, TypeScript | Onboarding, destination discovery, itinerary editing, saved trips and the interactive map |
| Styling | Tailwind CSS | Responsive layouts and consistent interface components |
| Backend | Python, FastAPI | Versioned REST API under `/api/v1` and modules for recommendations, itineraries, weather and assistant requests |
| API contracts | Pydantic, OpenAPI | Request validation, response schemas and API documentation |
| Database | Supabase PostgreSQL | Traveler preferences, destinations, points of interest, trips, itinerary items and saved changes |
| Authentication | Supabase Auth | Registration, email verification, sign-in and password recovery |
| Transactional email | Brevo SMTP | Delivery of authentication emails and the application’s welcome email |
| Interactive maps | Leaflet, React Leaflet | Destination exploration, selectable markers and day-by-day itinerary views |
| Geographic data | OpenStreetMap, Overpass API | Import of point-of-interest coordinates, categories, source identifiers and available metadata |
| Machine learning | Python, pandas, scikit-learn | Training, evaluation and inference for personalized destination ranking |
| Weather | Open-Meteo Forecast API | Destination-local forecasts and weather-aware suggestions for scheduled activities |
| Conversational assistant | OpenAI API through FastAPI | Interpretation of natural-language requests as structured itinerary changes |
| Testing | pytest, Vitest, React Testing Library, Playwright | Backend, frontend and end-to-end tests |
| Code quality | Ruff, ESLint, Prettier | Python and TypeScript checks and consistent formatting |
| Hosting | Vercel, Render, Supabase | Frontend on Vercel, backend on Render, database and authentication on Supabase |
| Source control and CI/CD | GitHub, GitHub Actions | Pull requests, automated checks and release workflows |
| Project management | Jira, Scrum | Product backlog, sprint planning, acceptance criteria and delivery tracking |

### 2.1 Proposed additional engineering standards

- REST API with `/api/v1` prefix.
- Pydantic models for input and output validation.
- SQL migration files managed in version control.
- `pytest` for Python tests.
- Vitest and React Testing Library for frontend tests.
- Playwright for end-to-end tests.
- ESLint and Prettier for TypeScript.
- Ruff for Python linting.
- OpenAPI documentation generated by FastAPI.
- Environment variables for credentials and service configuration.

### 2.2 Deployment architecture

**Browser / Next.js**
- Responsible for rendering and client-side interaction.
- Handles registration and sessions through Supabase Auth.
- Calls FastAPI for application business operations.
- Displays maps, recommendations and itineraries.

**FastAPI**
- Validates authenticated requests.
- Implements recommendation, itinerary and budget logic.
- Loads and executes the trained ML model.
- Accesses PostgreSQL.
- Integrates with OpenAI and weather services.

**Supabase**
- Stores authentication identities.
- Stores user profiles, destinations, POIs and trips.
- Enforces data access restrictions.

**Offline data processing**
- Collects and normalizes destination/POI data.
- Generates destination feature datasets.
- Trains and evaluates ML models.
- Publishes model artifacts and imports validated geographic records.

The backend will be a modular monolith rather than a collection of separately deployed microservices.

This keeps the PoC architecture simple while allowing internal separation of responsibilities.

---

## 3. User Profiling and Onboarding

### 3.1 General behavior

Immediately after verifying their email address, new users must complete a questionnaire.

The questionnaire contains nine fixed questions. The available questions and answer options are defined by the application, not generated by an LLM.

Answers are stored persistently and transformed into features used by the recommendation engine.

Users can update their profile later.

### 3.2 Proposed questionnaire

| ID | Question | Answer format |
|---|---|---|
| Q1 | How interested are you in culture, nature, adventure, relaxation, gastronomy and nightlife? | Six scores, 0–5 |
| Q2 | What kind of environment do you prefer? | Urban / Nature / Mixed |
| Q3 | What is your preferred travel pace? | Relaxed / Balanced / Active |
| Q4 | How structured do you prefer your days? | Structured / Balanced / Flexible |
| Q5 | What accommodation comfort level do you generally prefer? | Economy / Standard / Comfort |
| Q6 | How interested are you in trying local food? | Low / Medium / High |
| Q7 | What climate do you prefer? | Cool / Mild / Warm / No preference |
| Q8 | How tolerant are you of rainy weather? | Low / Medium / High |
| Q9 | How comfortable are you with crowded tourist destinations? | Low / Medium / High |

### 3.3 User Profile

The persistent profile includes:

- Six normalized interest scores in the range 0–1.
- Preferred environment.
- Travel pace.
- Scheduling flexibility.
- Accommodation comfort preference.
- Food exploration preference.
- Climate preference.
- Rain tolerance.
- Crowd tolerance.
- Questionnaire version and completion status.

The six interest scores are normalized by dividing their original values by five.

### 3.4 Trip Preferences

Trip preferences are collected separately for each vacation:

- Start date.
- End date.
- Budget in EUR.
- Number of travelers.
- Destination ID, when the destination is already known.
- Optional overrides to profile preferences.

Trip preferences override corresponding profile defaults only for the current trip.

### 3.5 Validation

- A verified account is required before profile submission.
- All nine questions must be answered.
- At least one of the six interest scores must be greater than zero.
- The backend validates allowed answer values and questionnaire version.
- Onboarding is marked complete only after successful persistence.

---

## 4. Destination Catalog

### 4.1 Scope

The PoC contains exactly 35 supported destinations, primarily located in Europe.

Each destination must have:

- Unique identifier and slug.
- City and country.
- Geographic coordinates.
- IANA timezone.
- Description and supported activity categories.
- Six interest-category scores.
- Indicative affordability information.
- Monthly climatic characteristics.
- Associated POIs.

### 4.2 Confirmed destination catalog (VOY-60)

Confirmed on December 1, 2026 (Decision `D-01`, Jira `VOY-60`). See [final-destination-catalog.md](final-destination-catalog.md) and [decision-log.md](../decisions/decision-log.md).

**City Break & Cultural Tourism (17 destinations)**

Paris (France), Rome (Italy), Barcelona (Spain), Madrid (Spain), Lisbon (Portugal), Amsterdam (Netherlands), Prague (Czechia), Vienna (Austria), Florence (Italy), Venice (Italy), Athens (Greece), Istanbul (Türkiye), Tokyo (Japan), New York City (United States), Marrakech (Morocco), Budapest (Hungary), and Bucharest (Romania).

**Beach & Seaside Tourism (11 destinations)**

Santorini (Greece), Palma de Mallorca (Spain), Zakynthos (Greece), Antalya (Türkiye), Dubai (United Arab Emirates), Mamaia (Romania), Ibiza (Spain), Tenerife (Spain), Mykonos (Greece), Miami (United States), and Punta Cana (Dominican Republic).

**Mountain & Ski Tourism (4 destinations)**

Val Thorens (France), Cortina d'Ampezzo (Italy), Bansko (Bulgaria), and Poiana Brașov (Romania).

**Nature & Adventure Tourism (3 destinations)**

Interlaken (Switzerland), Bled (Slovenia), and Tromsø (Norway).

Destination names, stable identifiers, geographic boundaries, feature scores, and monthly climate attributes must be finalized in the database seed (`supabase/seed.sql`) before ML training and POI ingestion. Use the term `destination` rather than `city` across new interfaces and datasets, as the catalog includes cities, islands, and resorts.

### 4.3 Coverage requirements

- All 35 destinations must exist in the destination database.
- Each eligible destination must have at least 30 usable POIs before being enabled for complete trip planning.
- At least three demonstration destinations should receive additional manual data verification.
- Destinations with insufficient POI coverage must not be presented as fully supported for itinerary generation.

---

## 5. Machine Learning – Destination Ranking

### 5.1 Objective

The required ML component predicts a compatibility score between a traveler and a destination.

**Input:** User Profile + Trip Preferences + Destination Features.

**Output:** A predicted compatibility score in the range 0–100.

The backend evaluates every eligible destination and sorts the predictions in descending order.

The interface displays the Top 5 by default, with an option to browse the complete ranking.

### 5.2 Feature groups

**Traveler features**

- Six interest scores.
- Preferred environment.
- Travel pace.
- Accommodation comfort level.
- Climate preference.
- Rain tolerance.
- Crowd tolerance.

**Trip features**

- Travel month or seasonal representation.
- Number of days.
- Budget per traveler.
- Total group size.

**Destination features**

- Culture suitability.
- Nature suitability.
- Adventure suitability.
- Relaxation suitability.
- Gastronomy suitability.
- Nightlife suitability.
- Indicative daily cost.
- Average temperature during the selected month.
- Seasonal precipitation characteristics.
- Tourism/crowding indicator, if reliable data is available.

Categorical features will be encoded consistently through the training and inference pipeline.

The destination name or ID should not be used as a shortcut for memorizing target scores if the model is intended to learn from meaningful destination attributes.

### 5.3 Dataset creation

A training example represents a traveler-profile/destination pair.

Proposed initial dataset:

- 30 representative synthetic traveler profiles.
- 35 supported destinations.
- 1,050 profile–destination pairs.
- Each pair has a compatibility score assigned using a documented evaluation rubric.
- A subset of ratings is independently reviewed by at least two team members.

The evaluation rubric should consider interest alignment, climate suitability and budget compatibility.

Ratings must be labeled as human-curated or synthetic as appropriate. They must not be described as real tourist satisfaction data.

### 5.4 Target variable

`compatibility_score`: numerical value between 0 and 100.

The target is obtained from documented human judgments rather than generated blindly from the exact scoring formula used as a baseline.

A weighted scoring formula may be used as a comparison baseline, but learning to replicate it does not independently demonstrate recommendation quality.

### 5.5 Training strategy

**Initial algorithm:** `RandomForestRegressor`.

**Baseline:** Deterministic feature-based weighted score.

**Training process:**

1. Validate dataset consistency.
2. Split data by traveler profile to prevent leakage between training and evaluation.
3. Preprocess categorical and numerical features.
4. Train the regression model.
5. Compare against the deterministic baseline.
6. Evaluate MAE, RMSE and ranking quality such as NDCG@5.
7. Save the fitted preprocessing pipeline and model.
8. Integrate the model into FastAPI.
9. Include the model version in recommendation responses.

A holdout set must contain profiles not seen during model training.

### 5.6 Inference

At runtime:

1. Retrieve the authenticated user's profile.
2. Validate the requested travel dates and budget.
3. Load features for all active destinations.
4. Add trip- and season-specific features.
5. Run batch prediction.
6. Clamp predictions to the permitted score range if necessary.
7. Apply separately documented eligibility checks.
8. Sort destinations and return the ranking.

A destination can be highly compatible while exceeding the user's indicative budget. The response should expose affordability separately rather than hiding this information inside the ML score.

### 5.7 Model acceptance criteria

- A real fitted scikit-learn model is invoked during recommendation requests.
- The model artifact and preprocessing logic are versioned.
- Predictions have valid numeric scores.
- The same input produces the same prediction for a fixed model version.
- Evaluation uses held-out traveler profiles.
- Model metrics and baseline comparison are documented.
- If the model performs poorly, this is disclosed rather than presenting the predictions as validated travel preferences.

A separate traveler-classification model is not required for the current approved scope.

---

## 6. POI Data Collection

### 6.1 Data source

**Proposed:** OpenStreetMap data imported using Overpass API or appropriate OSM extracts.

Data collection occurs offline through controlled import scripts.

The normal application request flow should read from PostgreSQL rather than contacting Overpass every time a user opens a city.

### 6.2 POI categories

Primary categories:

- `museum`
- `landmark`
- `park`
- `restaurant`
- `cafe`
- `nature`
- `adventure`
- `entertainment`
- `nightlife`
- `other`

Every POI has one primary category and may have multiple interest tags.

### 6.3 POI data fields

- ID.
- Destination ID.
- Name.
- Primary category.
- Interest tags.
- Latitude and longitude.
- Description, when available.
- Indicative admission cost, when available.
- Expected visit duration.
- Indoor/outdoor classification.
- Opening-hours information, when available.
- External website.
- Original source identifier.
- Source type and import timestamp.
- Verification status.

Unknown prices and opening hours must remain unknown rather than being silently replaced with zero or assumed opening times.

### 6.4 Import pipeline

1. Select destination geographic boundaries.
2. Query candidate POIs.
3. Map source tags to Voyage categories.
4. Remove duplicates.
5. Reject missing coordinates or unusable records.
6. Normalize names and metadata.
7. Enrich records with curated estimates where appropriate.
8. Insert or upsert into PostgreSQL.
9. Produce a coverage and quality report.

### 6.5 Data quality

For each city, validate:

- Sufficient usable POIs.
- Presence of multiple activity categories.
- Valid coordinates.
- Unique source identifiers.
- No obvious duplicate attractions.
- Source and attribution information.
- Presence of sufficient data for itinerary generation.

Respect applicable OpenStreetMap licensing, attribution and API usage requirements.

---

## 7. Personalized POI Recommendations

### 7.1 Objective

After the user selects a city, the application displays an interactive map containing supported POIs.

Voyage also computes a personalized ranking and highlights the Top 15.

This recommendation process is distinct from the mandatory ML destination regression model.

### 7.2 Proposed MVP scoring

The initial recommendation engine uses a deterministic score:

| Component | Weight |
|---|---:|
| Alignment with user interests | 50% |
| Fit with activity budget | 20% |
| Seasonal/weather suitability | 15% |
| Data completeness and verified relevance | 15% |

Scores are normalized to the range 0–100.

A diversity-aware selection step prevents the final Top 15 from being dominated unnecessarily by one POI category.

For example, a user who strongly prefers culture and gastronomy should receive a mixture of museums, landmarks and food-related POIs rather than 15 museums.

### 7.3 User interaction

Users can:

- View the full POI catalog on the map.
- Filter by category.
- View the Top 15 recommendations.
- Select or deselect recommended POIs.
- Add other available POIs to their shortlist.
- See approximate costs and expected visit duration.
- Open external information links.

A POI's presence in the Top 15 does not guarantee inclusion in the final itinerary.

The itinerary engine selects activities based on trip duration and feasibility.

### 7.4 Future ML extension

A separate POI regression or learning-to-rank model may replace deterministic scoring when a reliable labeled dataset is available.

This is a stretch feature, not a dependency of the destination ML model.

---

## 8. Interactive Map

### 8.1 Shared map component

The frontend should implement one reusable React Leaflet map component supporting two modes.

### 8.2 Explore Mode

Displays:

- All available POIs for the selected city.
- Category-specific markers.
- Highlighted Top 15 attractions.
- POI information popups.
- Category filters.
- POI selection controls.

The ranking list and the map must remain synchronized.

Selecting a recommended attraction should focus its location on the map.

### 8.3 Itinerary Mode

Displays:

- Only the POIs selected for the itinerary.
- Activity markers associated with the corresponding day.
- Day filters.
- Activity times.
- The planned order of visits.
- Updated markers after itinerary modifications.

Line segments connecting stops may be displayed for orientation, but they must not be described as verified walking or driving routes unless a routing service calculates them.

### 8.4 Technical requirements

- Map rendering uses Leaflet/React Leaflet.
- POI data is retrieved from FastAPI.
- Geographic coordinates come from stored POI records.
- Mapping attribution is displayed.
- The map handles empty and unavailable datasets.
- Changes to the itinerary update map markers without requiring a full application reload.

---

## 9. Itinerary Generation

### 9.1 Objective

Generate a feasible day-by-day schedule based on:

- Destination.
- Travel dates.
- User interests.
- POI ranking and user selections.
- Activity duration.
- Estimated cost.
- Approximate geographic proximity.
- Available opening-hours information.
- Weather suitability when reliable forecast data is available.

### 9.2 Initial scheduling strategy

For the MVP, use a deterministic itinerary-generation algorithm.

1. Retrieve eligible POIs.
2. Prioritize user-selected attractions.
3. Fill remaining candidates using the POI recommendation score.
4. Group geographically close POIs.
5. Distribute activities across travel days.
6. Allocate time slots based on expected visit duration.
7. Avoid scheduling the same POI twice.
8. Respect known opening-hours restrictions.
9. Calculate indicative activity costs.
10. Return the ordered itinerary.

### 9.3 Time slots

Proposed initial slots:

- Morning: 09:00–12:00.
- Afternoon: 13:00–17:00.
- Evening: 18:00–21:00.

These slots represent scheduling windows, not guarantees that attractions are open.

The engine should support variable activity durations rather than requiring every activity to occupy an entire slot.

### 9.4 Scheduling constraints

- Planned activities must not overlap.
- An activity must belong to a date within the trip.
- User-pinned attractions receive priority.
- Known opening hours must be respected.
- Unknown opening hours must be explicitly indicated.
- No activity can be scheduled more than once unless the user specifically requests it.
- The engine must handle insufficient eligible POIs without inventing additional attractions.

### 9.5 Supported duration

Proposed MVP limit: 1–7 calendar days, subject to approval.

The number of itinerary days is inclusive of both the start and end dates.

All scheduled times are interpreted in the destination's local timezone.

---

## 10. Budget Estimation

### 10.1 Input

The user enters:

- Total travel budget in EUR.
- Number of travelers.
- Start and end dates.

The system calculates a per-person reference budget.

### 10.2 Included cost categories

Proposed scope:

- Indicative accommodation allowance.
- Food allowance.
- Local transportation allowance.
- Estimated paid attraction entry fees.

Accommodation and daily allowances use destination-specific reference data rather than pretending to represent live offers.

### 10.3 Excluded categories

- Flights and intercity transportation to the destination.
- Travel insurance.
- Visas and administrative fees.
- Shopping and discretionary spending.
- Optional services not represented in the itinerary.
- Unavailable taxes or provider-specific fees.

These exclusions must be visible to users.

### 10.4 Estimation logic

The cost estimator computes:

- Accommodation allowance × number of nights × travelers.
- Food allowance × trip days × travelers.
- Local transport allowance × trip days × travelers.
- Known admission costs for scheduled attractions × applicable travelers.

Restaurant POIs should not add a second food charge when their consumption is already represented by the food allowance.

Unknown prices are identified as unavailable rather than treated as free.

### 10.5 Output

The interface displays:

- Estimated total.
- Cost breakdown by category.
- User budget.
- Estimated remaining budget or overrun.
- Data quality warnings.
- Statement that all prices are indicative.

---

## 11. Weather Integration

### 11.1 Provider

Proposed: Open-Meteo.

### 11.2 Weather data

Use actual forecast data only when the requested travel dates are within the provider's supported forecast horizon.

For more distant travel dates, use historical monthly climate characteristics or relevant climate estimates.

The interface must clearly distinguish:

- Weather forecast.
- Historical seasonal estimate.
- Unavailable weather information.

### 11.3 Weather adaptation

The initial weather integration can:

- Flag outdoor activities under unfavorable forecast conditions.
- Suggest suitable indoor alternatives.
- Notify the user when an itinerary contains potentially weather-sensitive activities.

The application must not automatically modify saved trips without an explicit action or approved rule.

Advanced automatic replanning is a stretch feature.

---

## 12. AI Assistant

### 12.1 Objective

Allow users to request changes to their itinerary in natural language.

Example:

"Replace the afternoon park visit with a museum under €20, but keep my morning activities."

### 12.2 Architecture

The OpenAI API is invoked exclusively through FastAPI.

The frontend does not receive an OpenAI API key.

### 12.3 Assistant input

- User request.
- Relevant trip parameters.
- Existing itinerary.
- Available candidate POIs.
- Budget and scheduling constraints.

The backend sends only the information necessary to process the request.

### 12.4 Assistant output

The LLM returns a structured modification proposal containing:

- Requested operation.
- Affected itinerary item.
- Proposed replacement POI, if applicable.
- Proposed date/time adjustment.
- Optional explanation.

The LLM is not permitted to create arbitrary database records or execute unrestricted modifications.

### 12.5 Validation and execution

1. Receive the user's message.
2. Retrieve current trip context.
3. Request structured output from the LLM.
4. Validate the proposed operation.
5. Check POI existence, dates, time conflicts and budget constraints.
6. Present a preview of the proposed changes.
7. Apply the changes only after user confirmation.
8. Persist the updated itinerary.
9. Refresh the map.

Model names and specific API configuration should be supplied through environment variables and finalized through a small integration test.

---

## 13. Database Design

### 13.1 Naming standards

- PostgreSQL tables use `snake_case`.
- Primary keys use UUID.
- Foreign keys are explicitly named using `_id`.
- Enumerated values use documented lowercase identifiers.
- Timestamps use `timestamptz`.
- Currency amounts use `numeric`, not floating-point types.
- All user-owned records contain ownership information.
- Schema modifications are maintained through versioned migrations.

### 13.2 Proposed tables

| Table | Main fields |
|---|---|
| `user_profiles` | user_id, interest_scores, profile_preferences, onboarding_completed, questionnaire_version |
| `profile_answers` | user_id, question_key, answer_value, questionnaire_version |
| `destinations` | id, slug, city, country, latitude, longitude, timezone, active |
| `destination_features` | destination_id, interest_category_scores, affordability_indicators |
| `destination_monthly_climate` | destination_id, month, average_temperature, precipitation_indicators |
| `points_of_interest` | id, destination_id, name, category, tags, latitude, longitude, estimated_cost, duration, opening_hours, source |
| `trips` | id, user_id, destination_id, start_date, end_date, total_budget_eur, traveler_count, status |
| `trip_poi_selections` | trip_id, poi_id, selected_by_user, pinned |
| `itinerary_items` | id, trip_id, poi_id, scheduled_date, start_time, end_time, position |
| `trip_cost_estimates` | trip_id, estimated_total, cost_breakdown, calculated_at |
| `recommendation_feedback` | user_id, destination_id, feedback_value, created_at |

`recommendation_feedback` is optional for the first release.

### 13.3 Relationships

- One authenticated user has one primary travel profile.
- One profile has multiple questionnaire answers.
- One destination has many POIs.
- One destination has multiple monthly climate records.
- One user can create multiple trips.
- One trip belongs to one destination.
- One trip contains multiple POI selections.
- One trip contains multiple itinerary items.
- One itinerary item references one stored POI.

### 13.4 Authentication ownership

Supabase Auth manages user identity and credentials.

Application tables reference the authenticated user's UUID.

The application must not implement or store its own plaintext passwords.

### 13.5 Access control

Row Level Security must protect user-owned data.

Users can access and modify only their own profiles, trips and itinerary items.

Destination and POI catalog data may be publicly readable but should be writable only by authorized backend/import processes.

Secrets and privileged Supabase credentials must never be exposed through browser code.

---

## 14. REST API Contract

### 14.1 General standards

Base prefix: `/api/v1`

- Requests and responses use JSON, except file exports.
- Authenticated requests provide a Supabase access token.
- FastAPI verifies tokens and identifies the authenticated user.
- Inputs are validated using Pydantic.
- Error responses follow a consistent structure.
- OpenAPI is the authoritative endpoint documentation.

### 14.2 Proposed endpoints

| Method | Endpoint | Responsibility |
|---|---|---|
| GET | `/profile` | Retrieve current user profile |
| PUT | `/profile` | Save or update profile |
| GET | `/destinations` | List supported destinations |
| POST | `/recommendations/destinations` | Generate ML destination ranking |
| GET | `/destinations/{id}/pois` | Retrieve POIs for a destination |
| POST | `/recommendations/pois` | Generate personalized POI ranking |
| POST | `/trips` | Create a draft trip |
| GET | `/trips` | Retrieve user's saved trips |
| GET | `/trips/{id}` | Retrieve trip details |
| PUT | `/trips/{id}/shortlist` | Save selected POIs |
| POST | `/trips/{id}/generate` | Generate an itinerary |
| PATCH | `/trips/{id}/items/{item_id}` | Edit a scheduled activity |
| POST | `/trips/{id}/assistant/preview` | Propose an LLM-driven modification |
| POST | `/trips/{id}/assistant/apply` | Apply a validated proposal |
| GET | `/trips/{id}/costs` | Retrieve budget estimate |
| GET | `/trips/{id}/weather` | Retrieve weather information |
| GET | `/trips/{id}/export.pdf` | Export the itinerary |

Authentication registration, verification, login and password recovery use Supabase Auth rather than duplicating those services in FastAPI.

### 14.3 Destination recommendation request

Expected fields:

- `start_date`: ISO date string.
- `end_date`: ISO date string.
- `budget_eur`: positive decimal.
- `traveler_count`: positive integer.

The user profile is retrieved using the authenticated identity. The client cannot request another user's profile.

### 14.4 Destination recommendation response

Each result contains:

- `destination_id`
- `city`
- `country`
- `compatibility_score`
- `estimated_cost_eur`
- `budget_fit`
- `recommendation_reasons`
- `model_version`

The response also identifies the ranking timestamp and the source of seasonal information.

### 14.5 POI recommendation response

Each item contains:

- `poi_id`
- `name`
- `category`
- `latitude`
- `longitude`
- `recommendation_score`
- `estimated_cost_eur`, nullable
- `estimated_duration_minutes`, nullable
- `is_top_recommendation`

### 14.6 API errors

Standard error categories:

- `400`: Invalid operation.
- `401`: Missing or invalid authentication.
- `403`: Insufficient permissions.
- `404`: Resource not found.
- `409`: Conflicting update or invalid resource state.
- `422`: Input validation failure.
- `429`: Rate limit exceeded.
- `503`: Required service unavailable.

Errors should include a machine-readable code and a readable message.

Internal stack traces must never be returned to the browser.

---

## 15. Frontend Requirements

### 15.1 Proposed routes

| Page | Route |
|---|---|
| Landing | `/` |
| Register | `/register` |
| Login | `/login` |
| Email verification | `/verify-email` |
| Password recovery | `/forgot-password` |
| Onboarding | `/onboarding` |
| Dashboard | `/dashboard` |
| Trip setup | `/plan` |
| Destination discovery | `/discover` |
| Destination exploration | `/destinations/[slug]` |
| Trip itinerary | `/trips/[id]` |
| User profile | `/profile` |

### 15.2 Frontend requirements

- Responsive layout.
- Reusable UI components.
- Persistent authenticated session.
- Route protection.
- Loading, empty and error states.
- Form validation.
- Accessible labels and keyboard interaction for primary actions.
- Reusable map component.
- Clear separation between frontend presentation logic and backend business logic.

The map should be mounted client-side in Next.js where browser-only mapping functionality is required.

---

## 16. Full Feature Scope and Delivery Priority

**P0:** Required for the first end-to-end PoC.  
**P1:** Required for the extended demonstration if the core is stable.  
**P2:** Full-scope feature that can be deferred.

| ID | Feature | Priority |
|---|---|---|
| FR-01 | Account registration | P0 |
| FR-02 | Email verification | P0 |
| FR-03 | Welcome email | P1 |
| FR-04 | Login | P0 |
| FR-05 | Password recovery | P1 |
| FR-06 | Travel preference profile | P0 |
| FR-07 | Trip setup | P0 |
| FR-08 | ML destination recommendations | P0 |
| FR-09 | Day-by-day itinerary generation | P0 |
| FR-10 | Activity scheduling by time slot | P0 |
| FR-11 | Personalized attraction recommendations | P0 |
| FR-12 | Accommodation recommendations/external links | P2 |
| FR-13 | Interactive map | P0 |
| FR-14 | Weather forecasts and adaptation | P1 |
| FR-15 | Trip cost estimation | P0 |
| FR-16 | Budget comparison | P0 |
| FR-17 | Conversational AI assistant | P1 |
| FR-18 | Save a trip | P0 |
| FR-19 | Trip history | P1 |
| FR-20 | Edit saved itineraries | P1 |
| FR-21 | PDF export | P2 |

The priorities above are proposed and do not remove the P1/P2 features from the documented full product scope.

---

## 17. Non-Functional Requirements

### 17.1 Security

- HTTPS for deployed services.
- Supabase Auth for identity management.
- Verified authentication tokens for protected backend endpoints.
- Database Row Level Security.
- All credentials stored as environment secrets.
- Server-side input validation.
- Rate limiting for expensive endpoints.
- No unrestricted database operations by the LLM.
- No production credentials or private user data committed to GitHub.

### 17.2 Reliability

- Errors from external services must be handled.
- Missing weather data must not prevent basic trip creation.
- Missing admission prices must be reported accurately.
- Database writes for itinerary changes must be transactional.
- Generated itineraries must reference valid destination and POI IDs.

### 17.3 Performance targets

Proposed for the PoC under normal conditions, with a warm backend:

- Destination ranking: within approximately 3 seconds.
- POI ranking: within approximately 3 seconds.
- Basic itinerary generation: within approximately 5 seconds.
- Common database reads should be indexed appropriately.

Performance targets should be measured and documented, not presented as guarantees before testing.

### 17.4 Maintainability

- Modular code.
- Shared API schemas.
- Versioned database migrations.
- Unit tests for core scoring and scheduling logic.
- Documentation for local setup and deployment.
- Automated checks on pull requests.

---

## 18. Testing and Acceptance Criteria

### AC-01 – Authentication

Given a registered but unverified account, when the user attempts to access protected application functionality, the application must require successful verification.

### AC-02 – Onboarding

Given a newly verified user, when the questionnaire has not been completed, the application must redirect the user to onboarding.

### AC-03 – Profile persistence

Given a completed questionnaire, when the user logs out and back in, the stored answers and derived profile must remain available.

### AC-04 – ML destination ranking

Given a valid profile and trip preferences, when the user requests destination recommendations, the system must execute the trained ML model and return eligible destinations ordered by compatibility score.

### AC-05 – Known destination flow

Given an authenticated user who selects a supported destination directly, the system must allow the user to proceed to destination exploration without requiring destination ranking.

### AC-06 – Explore Map

Given a supported city with imported POIs, the map must display valid markers and support category filtering.

### AC-07 – Top 15

Given an authenticated user and a supported city, the system must generate up to 15 personalized POI recommendations, ordered according to the approved scoring strategy.

### AC-08 – POI selection

Given a displayed recommendation, the user must be able to add or remove it from their trip shortlist, and the selection must persist.

### AC-09 – Itinerary generation

Given a valid trip and suitable POIs, the application must create a schedule without overlapping activities or invalid dates.

### AC-10 – Budget estimation

Given a generated itinerary, the application must display a cost breakdown and distinguish known, estimated and unavailable prices.

### AC-11 – Saved trips

Given a saved trip, the user must be able to retrieve it after starting a new authenticated session.

### AC-12 – Access control

Given two different accounts, one user must not be able to read or modify the other user's private trips.

### AC-13 – Weather

Given travel dates outside the forecast horizon, the application must not present historical climate information as an actual forecast.

### AC-14 – AI-assisted editing

Given a valid itinerary and a natural-language change request, the system must validate suggested modifications before applying them and must not invent unsupported POIs.

### AC-15 – Deployment

Given the deployed frontend and backend, both primary user workflows must function using the production database and configured environment variables.

---

## 19. Project Structure

Recommended monorepo layout:

```text
voyage/
  frontend/
    src/
      app/
      components/
      features/
      lib/
      types/
    public/

  backend/
    app/
      api/
      core/
      schemas/
      services/
      repositories/
      ml/
    tests/

  ml/
    data/
    notebooks/
    training/
    evaluation/
    artifacts/

  data/
    importers/
    normalization/
    seed/
    validation/

  supabase/
    migrations/
    seed.sql

  docs/
    architecture/
    api/
    decisions/
    project-management/

  .github/
    workflows/
```

A shared API contract must be maintained whenever frontend and backend development occur in parallel.

---

## 20. Team Responsibilities

### Confirmed responsibilities

| Member | Responsibility |
|---|---|
| Dincă Alexia-Maria | Project management, full-stack development, data and AI |
| Chiriac Adrian-Florin | Backend development and interactive maps |
| Preduț Andreea-Denisa | Full-stack development, frontend focus |
| Șapcă Roman-Ștefan | Machine Learning |
| Aurel Mihai-Cristian | To be assigned |
| Bulai Denis-Mihail | To be assigned |
| Ghiluță Denis-Cristian | To be assigned |
| Nedelcu Bogdan-Gabriel | To be assigned |
| Nicola Yanys-Daniel | To be assigned |

### Workstreams requiring accountable owners

- Authentication and user profiles.
- Frontend design and onboarding.
- Destination catalog and POI ingestion.
- ML training and evaluation.
- Backend APIs and database.
- Interactive maps.
- Itinerary and cost estimation.
- LLM integration.
- Testing, CI/CD and deployment.

Each Jira epic must have one accountable owner, with collaborators and reviewers identified separately.

Do not assign unconfirmed responsibilities to specific people without team approval.

---

## 21. Proposed Delivery Milestones

| Period | Target |
|---|---|
| November 25–27 | Architecture, repository, database migrations, authentication foundation, dataset design |
| November 28–30 | Onboarding, destination catalog, first POI import, initial ML training |
| December 1–4 | ML API integration, destination exploration, maps, POI ranking, itinerary generation |
| December 5–7 | End-to-end integration, saved trips, budget, P1 features where feasible, testing |
| December 8 | Final validation, deployment and demonstration |

Development should be organized around vertical slices rather than waiting for all backend work to finish before frontend integration begins.

A minimal complete flow should be tested on one destination as early as possible, then expanded to the full supported catalog.

---

## 22. Minimum Release Gate

The first PoC is considered technically complete only when:

1. A user can register, verify their email and log in.
2. The user completes onboarding and has a persistent profile.
3. The user can configure a trip.
4. The application provides recommendations using a trained regression model.
5. The user can select a supported city.
6. The user can explore the city's POIs on a working map.
7. The user can view a personalized attraction shortlist.
8. The user can generate an itinerary containing real stored POIs.
9. Estimated costs and budget status are visible.
10. The user can save and retrieve the itinerary.
11. Both destination-discovery and direct-destination workflows pass end-to-end testing.
12. The application is accessible through the deployed frontend and backend.

---

## 23. Decisions Requiring Final Approval

The following items are proposed, not yet formally approved:

| ID | Decision | Proposed baseline |
|---|---|---|
| D-01 | Exact destination catalog | **Confirmed (VOY-60, Dec 1, 2026):** 35 destinations across 4 primary tourism categories (see [final-destination-catalog.md](final-destination-catalog.md) and [decision-log.md](../decisions/decision-log.md)) |
| D-02 | Onboarding content | Nine fixed questions |
| D-03 | ML supervision | Team-curated profile–destination ratings |
| D-04 | Initial regression algorithm | RandomForestRegressor |
| D-05 | POI sourcing | OSM/Overpass offline import |
| D-06 | POI recommendation | Deterministic scoring with diversity-aware Top 15 |
| D-07 | Budget scope | Accommodation, food, local transport and attractions; flights excluded |
| D-08 | Weather | Open-Meteo forecast + historical climate characteristics |
| D-09 | Itinerary planning | Deterministic, constraint-aware scheduler |
| D-10 | Database structure | Relational schema described in Section 13 |
| D-11 | API structure | Versioned REST endpoints described in Section 14 |
| D-12 | Delivery scope | P0/P1/P2 priorities in Section 16 |
| D-13 | Team allocation | Final workstream owners and reviewers |

These decisions should be recorded in the project's decision log before the implementation backlog is considered baselined.

---

## 24. Jira Readiness Criteria

An epic is ready for implementation when it has:

- Defined functional scope.
- Identified owner.
- Known dependencies.
- Approved technical approach.
- Relevant database entities and API contracts.
- Acceptance criteria.
- Estimated effort and priority.
- Relevant testing requirements.

A user story is ready when its expected behavior can be verified independently.

A Jira task is complete when its code is merged, automated checks pass, relevant acceptance criteria are met and the functionality is integrated into the shared application.

## More Details

## Team and delivery

The Voyage project team consists of 9 members.

Each backlog item describes a user outcome, its dependencies and the evidence required for acceptance. Track progress through working features that can be demonstrated from the browser. For example, “Select an itinerary stop and highlight its marker on the map” is complete when the interaction works with a saved trip and passes its acceptance test.

## Implementation and acceptance

### 1. Interactive maps and geographic data

Voyage provides two views through one reusable React Leaflet component.

| View | User interaction | Expected result |
|---|---|---|
| Explore a destination | Select a category, a place card or a marker | The map and list show the same filtered places. Selecting a place highlights it in both views and opens its details. |
| View an itinerary | Select a day and then a scheduled stop | The map shows the selected day’s stops, numbered in itinerary order. Selecting a stop focuses its marker. Selecting a marker reveals the corresponding itinerary item. |

**Data flow**

1. Import points of interest from OpenStreetMap through Overpass before serving the destination catalog. Start with one city and validate the full flow before importing the rest.
2. Store each place in PostgreSQL with an internal ID, destination ID, OSM element type and ID, name, category, latitude, longitude and available metadata. Use the OSM type and ID together as the source key so repeated imports update existing records.
3. Keep missing opening hours and prices explicitly unknown. Store application estimates separately from imported facts.
4. Serve places through FastAPI. Opening or filtering a map reads the stored catalog. Overpass availability therefore does not affect a normal browsing session.
5. Configure the base-map tile URL and attribution separately from the POI import. Display the required attribution on the map. If tiles fail to load, keep the itinerary list and place details usable.
6. Keep the selected itinerary item in shared frontend state. An itinerary item ID identifies a scheduled visit, including when the same place appears twice in one trip.

**Acceptance check.** Import the same city twice and verify that the place count stays stable. Open a two-day trip, select the second day and click its third stop. Marker 3 and the matching list item must become active. Repeat the interaction on a mobile viewport.

### 2. Machine learning and destination ranking

The model answers one question: *How well does each eligible destination fit this traveler and trip?* It predicts a compatibility score for each traveler–destination pair. FastAPI sorts the scores and returns the highest-ranked destinations. A traveler who has already chosen a destination proceeds directly to itinerary planning.

| Stage | Implementation decision |
|---|---|
| Training data | Build a versioned dataset of traveler profiles, trip context, destination attributes and team-curated relevance ratings. Document the rating scale and include examples of low, medium and high compatibility. |
| Inputs | Use questionnaire preferences and relevant destination characteristics, such as cultural attractions, nature, nightlife, typical cost level and seasonal suitability. Use only features available when a real recommendation is requested. |
| Reference method | Implement a weighted preference-matching score. Use it as the baseline for evaluating the trained model. |
| First trained model | Use a scikit-learn `Pipeline` for preprocessing and `RandomForestRegressor` for compatibility prediction. Train offline and load the versioned artifact in FastAPI. |
| Validation | Split by traveler profile before fitting preprocessing or models. Keep every row for the same profile in one split so the test set represents unseen travelers. |
| Evaluation | Use NDCG@3 as the primary metric because the user sees a ranked shortlist. Compute the metric separately for each held-out profile and average the results. Report MAE as a secondary measure on the documented rating scale. |
| Release decision | Compare the model and baseline on identical held-out profiles and candidate destinations. Record both results, the dataset version and the selected model version. Report a baseline win honestly if it occurs. |
| Inference | Apply eligibility rules, build features with the same schema used during training, score the candidates and return the ranked results. Resolve ties consistently. |

Destination ranking, POI selection and itinerary scheduling are separate operations. The regression model ranks **destinations**. Within a selected city, a deterministic score ranks **places** using preferences and diversity. The itinerary scheduler then places selected activities into days using available time, visit duration, known opening hours and estimated cost.

**Acceptance check.** Run the deployed recommendation flow for a culture-focused traveler and a nature-focused traveler. Inspect their top results and explanations. Verify that FastAPI invokes the fitted pipeline, that training and inference use the same features, and that the evaluation report includes the baseline comparison. If the model is unavailable, return the baseline ranking and record the fallback in application logs.

### 3. Weather integration and itinerary adaptation

FastAPI requests Open-Meteo data using the destination coordinates and local time zone. Match weather to each activity’s scheduled local date and time. Store the retrieval timestamp so the interface can show when the forecast was updated.

| Situation | Application behavior |
|---|---|
| A forecast covers the scheduled activity | Use the available hourly weather code, precipitation probability and temperature to assess the activity’s time slot. |
| Rain is likely during an outdoor activity | Flag the affected stop and suggest an available indoor alternative compatible with the traveler’s interests, budget and remaining time. Show the reason for the suggestion. |
| Only part of the trip has forecast coverage | Show forecasts for covered dates and mark the remaining dates as outside the forecast window. |
| The trip is outside the forecast window | Show seasonal context if available and label it as historical. Offer a forecast refresh closer to departure. |
| The provider times out | Use a recent cached response if available and display its timestamp. Otherwise show weather as unavailable and continue serving the itinerary. |
| The user accepts an alternative | Revalidate the schedule, save the selected change and refresh the itinerary list, map and cost estimate together. |

For the first release, use a configurable precipitation probability of **60%** as the starting threshold for suggesting an indoor alternative. Apply it only to activities tagged as outdoor and only when a probability is available for the scheduled time. The user decides whether to change a saved itinerary.

**Acceptance check.** Use fixed weather fixtures for a rainy afternoon, a dry day, a trip beyond forecast coverage and a provider timeout. A rainy afternoon should flag the affected outdoor visit while preserving an indoor visit scheduled that morning. All four cases must still allow the trip to open.

### 4. Implementation order

| Milestone | Deliverable | Completion evidence |
|---|---|---|
| 1. Establish the foundation | Repository, environment configuration, database migrations, authentication and a deployed frontend-to-backend connection | A verified user can sign in and open a protected page in the deployed application. |
| 2. Complete one city end to end | Import its POIs, expose them through FastAPI and display them on the exploration map | A place appears in both the list and map, and re-importing it creates no duplicate. |
| 3. Complete the known-destination flow | Generate and save a daily itinerary with time slots, estimated costs and synchronized map markers | A user can reopen a saved trip and see the same ordered stops, selected by day. |
| 4. Complete the undecided-traveler flow | Collect preferences, evaluate the ranking model and connect destination selection to itinerary generation | A user can choose a recommended destination and continue directly to a saved itinerary. |
| 5. Add weather and conversational editing | Weather-aware suggestions and validated changes requested through the assistant | Accepting a change updates the saved trip, map and cost estimate consistently. |
| 6. Validate the release | Expand catalog coverage, verify saved-trip history and PDF export, run end-to-end tests and check service fallbacks | Both user journeys pass on the deployed application. The exported itinerary matches the saved version. |

### 5. Definition of done

- The feature works through its normal user-facing entry point with realistic project data.
- Inputs and outputs match the documented API contract.
- Loading, empty and unavailable-data states are handled wherever they apply.
- Changes to a saved trip persist after signing out and signing back in.
- A trip is accessible only to its authenticated owner.
- Automated tests cover the main behavior and at least one relevant failure case.
- The acceptance check can be repeated using documented test data.


# Voyage – rules for AI assistants

## 🚨 GOLDEN RULE: DO NOT MAKE GIT ACTIONS YOURSELF

**Never run any git command that changes the repository.** This includes `git add`, `git commit`, `git push`, `git pull`, `git merge`, `git rebase`, `git checkout -b`, `git switch -c`, `git branch`, `git stash`, `git reset`, `git tag`, and creating or merging pull requests (`gh pr ...`).

Instead, when work is ready, **tell the team**:

- the **branch name** to create, and
- the **commit message** to use.

The team runs the git commands themselves.

Read-only commands such as `git status`, `git diff` and `git log` are allowed.

### Naming conventions to suggest

- Branches: `<type>/<short-description>`, for example `feature/onboarding-questionnaire`, `fix/map-marker-sync`, `chore/project-setup`
- Commits: [Conventional Commits](https://www.conventionalcommits.org/), for example `feat: add destination ranking endpoint`
- Types: `feat`, `fix`, `chore`, `docs`, `test`, `refactor`, `style`, `ci`

## Project notes

- Setup: `python setup.py` (see README.md). Python dependencies are pinned in `requirements.txt`. Frontend dependencies are in `frontend/package-lock.json`.
- Never commit `.env` files or put secret keys in `NEXT_PUBLIC_*` variables.

## Golden Rule for Coding: Keep all generated code and comments clean, simple, and professional. Avoid decorative separators or unnecessary character sequences such as ---, ===, or +++ in comments. Use concise, meaningful comments and consistent formatting to maintain readability without introducing visual clutter.