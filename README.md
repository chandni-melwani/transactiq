# TransactIQ

Explainable fraud detection and analyst prioritization: scores payment
transactions, builds a ranked investigation queue, and explains each flag.

> **Data note:** Built on PaySim, a synthetic mobile-money dataset. It does
> not contain real UPI transactions. Results demonstrate methodology, not
> production fraud-detection performance.

## Problem
Analysts can review only a limited number of transactions per day.
Which ones should they review first?

## Status
Work in progress. Currently: project setup and data exploration.

## Planned architecture
Data -> PostgreSQL -> ML model -> FastAPI -> Streamlit dashboard