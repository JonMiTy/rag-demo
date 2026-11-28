# rag-demo

## Author

[@JonMiTy](https://github.com/JonMiTy)

## Purpose

This project's intent is to demonstrate a simple RAG chatbot architecture for educational purposes. It is a web app that hosts a chatbot that answers prompts based on user-inputted data.

## Requirements

- Local Ollama model installed (or another LLM available)

## Tech Stack

| Layer | Tech |
| -- | -- |
| Frontend | Flask |
| Database | SQLite |
| LLM | Qwen 2.5 3B |
| Embedding model | all-MiniLM-L6-v2 |

## Web App

The web app contains three pages:
1. Chat
   - Chatbot that answers prompts based on user-submitted data according to the system prompt instructions
2. Submit Facts
   - A form for users to submit data to be added to the chatbot's knowledge base
   - Users must give a fact
   - Users must give a fact author
3. Admin
   - Administrative control over the information that the chatbot has access to
   - System prompt editing control
   - Knowledge submission approval
      - Data submissions are queued in
      - Admins either accept or reject them
      - Accepted submissions are added to the knowledge base
      - Rejected submissions are added to a list of rejected submissions

## Chatbot Purpose

- Default purpose is found in `PROMPT.md`; it can be overwritten in the admin page
- Initial knowledge base is found in `initial-facts.csv`

## Knowledge Base

### Submissions

Submissions are made by users and must be whitelisted by an admin before they are added to the knowledge base.

### Storage

One SQLite table: `facts(id, text, author, status)`, where status is pending, approved, or rejected

## Limits

- Fact submission character length limit
- Response token limit
- User prompt per minute

## Warnings

### Malicious prompts

A simple demo system like this shouldn't hold sensitive information, but malicious prompts could still cause performance issues 

Built-in protections:
- Response token limit

Recommended protections in the system prompt:
- Explicitly warn against malicious prompts
- Only allow answers to questions relevant to the chatbot's purpose
- Tell the chatbot to reply some form of "I don't know" if it can't find an answer