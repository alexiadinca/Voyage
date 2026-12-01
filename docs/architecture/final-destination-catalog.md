# Voyage – Final Destination Catalog

**Project:** Voyage – AI Travel Planner  
**Status:** Final destination selection  
**Date:** December 1, 2026  
**Total:** 35 destinations

This catalog replaces the proposed destination list in Section 4.2 of the Voyage Technical Specification v1.0. It defines the supported destinations for destination discovery, machine learning recommendations, interactive maps and itinerary generation.

## 1. City Break & Cultural Tourism (17 destinations)

| No. | Destination | Country |
|---:|---|---|
| 1 | Paris | France |
| 2 | Rome | Italy |
| 3 | Barcelona | Spain |
| 4 | Madrid | Spain |
| 5 | Lisbon | Portugal |
| 6 | Amsterdam | Netherlands |
| 7 | Prague | Czechia |
| 8 | Vienna | Austria |
| 9 | Florence | Italy |
| 10 | Venice | Italy |
| 11 | Athens | Greece |
| 12 | Istanbul | Türkiye |
| 13 | Tokyo | Japan |
| 14 | New York City | United States |
| 15 | Marrakech | Morocco |
| 16 | Budapest | Hungary |
| 17 | Bucharest | Romania |

## 2. Beach & Seaside Tourism (11 destinations)

| No. | Destination | Country |
|---:|---|---|
| 18 | Santorini | Greece |
| 19 | Palma de Mallorca | Spain |
| 20 | Zakynthos | Greece |
| 21 | Antalya | Türkiye |
| 22 | Dubai | United Arab Emirates |
| 23 | Mamaia | Romania |
| 24 | Ibiza | Spain |
| 25 | Tenerife | Spain |
| 26 | Mykonos | Greece |
| 27 | Miami | United States |
| 28 | Punta Cana | Dominican Republic |

## 3. Mountain & Ski Tourism (4 destinations)

| No. | Destination | Country |
|---:|---|---|
| 29 | Val Thorens | France |
| 30 | Cortina d'Ampezzo | Italy |
| 31 | Bansko | Bulgaria |
| 32 | Poiana Brașov | Romania |

## 4. Nature & Adventure Tourism (3 destinations)

| No. | Destination | Country |
|---:|---|---|
| 33 | Interlaken | Switzerland |
| 34 | Bled | Slovenia |
| 35 | Tromsø | Norway |

## 5. Catalog Summary

| Primary category | Count |
|---|---:|
| City Break & Cultural Tourism | 17 |
| Beach & Seaside Tourism | 11 |
| Mountain & Ski Tourism | 4 |
| Nature & Adventure Tourism | 3 |
| **Total** | **35** |

The three Romanian destinations are **Bucharest, Mamaia and Poiana Brașov**.

## 6. Implementation Notes

- Use the term `destination` rather than `city`, because the catalog includes cities, islands and resorts.
- The categories above describe the primary tourism type; they do not restrict a destination to a single traveler interest.
- Treat this catalog of 35 destinations as the authoritative list, and use it consistently across the database seed, ML datasets, destination recommendations, destination selector, interactive maps, POI import pipeline and itinerary generation.
- Define geographic coverage for each destination, particularly islands and resorts, before collecting POIs. Coverage must be explicitly defined for island destinations such as Ibiza, Tenerife and Mykonos and for resort destinations such as Punta Cana.
- Account for seasonality when evaluating beach and winter sports suitability.
- The catalog is finalized, but geographic boundaries, POI coverage, feature scores and training data still require implementation and validation.
