# Recipe-sharing app

A web app where people share and search recipes.
First version: post a recipe, browse, search by ingredient.
Not now: comments, mobile app.

## Rules
- Write tests for every new function

## Decisions
- D1 Stack: Next.js + PostgreSQL
- D2 Hosting: Fly.io

## M1 Setup (done)
- [x] T1 Create GitHub repo [you]
- [x] T2 Project skeleton

## M2 Recipes (current)
- [x] T3 Recipe data model
- [ ] T4 Post a recipe form
  - Status: in progress
  - Done when:
    - A recipe with title, ingredients and steps can be saved
    - Empty title shows an error
  - Plan (approved):
    1. Form component
    2. POST /api/recipes endpoint
    3. Validation
- [ ] T5 Create image hosting account [you]
- [ ] T6 Upload a photo with a recipe (after T4, T5)

## M3 User accounts
People can sign up and only edit their own recipes.

## M4 Online
The app runs on a public URL.

## Suggested
- [ ] T7 Handle very long ingredient lists (M2)

## Later
- Dark mode
