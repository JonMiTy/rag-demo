# CLAUDE.md

This is a teaching project. Students will read this code to learn how RAG works. Clarity always beats cleverness, brevity, or performance.

## Source of Truth

- `README.md` defines what to build. Follow it exactly.
- Do not add features, files, or dependencies the README doesn't list. Ask first.

## Comments

- Keep comments to one or two lines.
- Explain why and the big picture, not what each line does.
- Label each RAG step where it happens, for example `# Step 4: retrieve the most similar facts`.
- Give each function a one-line docstring saying what it does.

## Naming

- Use clear, full names over abbreviations: `question_embedding`, not `q_emb`.
- Name functions with verbs that say what they do: `retrieve_top_facts()`, `approve_fact()`.
- Put limits in named constants at the top of `app.py`, such as `MAX_FACT_LENGTH = 150`.

## Structure

- Keep functions short and focused on one job.
- Prefer plain loops and if statements over clever one-liners or nested comprehensions.
- Avoid classes, decorators, and abstractions unless Flask requires them.
- Order `app.py` top to bottom: settings, database, embeddings, retrieval, LLM call, routes.

## Style

- Follow PEP 8.
- Use f-strings for formatting.
- Keep HTML templates minimal, with little or no CSS and no JavaScript unless required.

## Errors

- Handle only the errors a student would hit, like Ollama not running or a missing field.
- Show a plain, friendly message instead of a stack trace.