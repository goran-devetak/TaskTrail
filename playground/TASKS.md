# Recipe-sharing app

## Goal
A web app where people share and search recipes.
First usable version: post a recipe, browse, search by ingredient.
Out of scope for now: comments, mobile app.

## Rules
<!-- Optional standing rules Claude must respect on every task -->
- Write tests for every new function

## Decisions
- D1 Stack: Next.js + PostgreSQL (2026-11-26; I know JavaScript, and it's simple to host)
- D2 Hosting: Fly.io (2026-11-26; free tier is enough for now)

## M1 Setup (complete 2026-11-27)
- [x] T1 Create GitHub repo [you] (confirmed 2026-11-26)
- [x] T2 Project skeleton [claude] (confirmed 2026-11-27)

## M2 Recipes (current)
- [x] T3 Recipe data model [claude] (confirmed 2026-11-28)
- [ ] T4 Post a recipe form [claude]
  - Status: in progress
  - Done when:
    - A recipe with title, ingredients and steps can be saved
    - Empty title shows an error
  - Plan (approved):
    1. Form component
    2. POST /api/recipes endpoint
    3. Validation
- [ ] T5 Create image hosting account [you]
  - Steps for you:
    1. Sign up at the image service
    2. Put the API key in `.env` as `IMAGE_API_KEY` (never in this file)
- [ ] T6 Upload a photo with a recipe [claude]
  - Depends on: T4, T5

## M3 User accounts
Goal: people can sign up and only edit their own recipes.
(not broken down yet)

## M4 Online
Goal: the app runs on a public URL.
(not broken down yet; will include server setup [you] and a deploy script [claude])

## Suggested (waiting for your OK)
- [ ] T7 Handle very long ingredient lists (found while working on T4)

## Later
- Idea: dark mode
