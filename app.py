"""A simple RAG chatbot that answers questions using only admin-approved facts."""

import csv
import os
import sqlite3
import time

import numpy as np
import requests
from flask import Flask, Response, redirect, render_template, request
from sentence_transformers import SentenceTransformer


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

MAX_FACT_LENGTH = 150
MAX_QUESTION_LENGTH = 200
MAX_RESPONSE_TOKENS = 200
TOP_FACTS_COUNT = 3
QUESTIONS_PER_MINUTE = 20000
RATE_LIMIT_WINDOW_SECONDS = 60

DATABASE_PATH = "facts.db"
PROMPT_PATH = "PROMPT.md"
SEED_FACTS_PATH = "initial-facts.csv"

OLLAMA_URL = "http://localhost:11434/api/chat"
LLM_MODEL = "qwen2.5:3b"
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")

app = Flask(__name__)


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

def get_connection():
    """Open a connection to the SQLite database."""
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def create_table():
    """Create the facts table if it does not exist yet."""
    with get_connection() as connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS facts ("
            "id INTEGER PRIMARY KEY, text TEXT, author TEXT, "
            "status TEXT, embedding BLOB)"
        )


def add_fact(text, author, status, embedding=None):
    """Save a new fact. The embedding stays NULL until the fact is approved."""
    embedding_bytes = None
    if embedding is not None:
        embedding_bytes = embedding.tobytes()
    with get_connection() as connection:
        connection.execute(
            "INSERT INTO facts (text, author, status, embedding) "
            "VALUES (?, ?, ?, ?)",
            (text, author, status, embedding_bytes),
        )


def get_fact(fact_id):
    """Return one fact by id, or None if it does not exist."""
    with get_connection() as connection:
        return connection.execute(
            "SELECT * FROM facts WHERE id = ?", (fact_id,)
        ).fetchone()


def get_facts_by_status(status):
    """Return every fact with the given status."""
    with get_connection() as connection:
        return connection.execute(
            "SELECT * FROM facts WHERE status = ? ORDER BY id", (status,)
        ).fetchall()


def set_fact_status(fact_id, status, embedding=None):
    """Change a fact's status, and store its embedding if one is given."""
    embedding_bytes = None
    if embedding is not None:
        embedding_bytes = embedding.tobytes()
    with get_connection() as connection:
        connection.execute(
            "UPDATE facts SET status = ?, embedding = ? WHERE id = ?",
            (status, embedding_bytes, fact_id),
        )


def count_facts():
    """Return how many facts are in the table."""
    with get_connection() as connection:
        return connection.execute("SELECT COUNT(*) FROM facts").fetchone()[0]


def load_seed_facts():
    """On first run, load initial-facts.csv as approved, embedded facts."""
    if count_facts() > 0:
        return
    with open(SEED_FACTS_PATH, newline="", encoding="utf-8") as seed_file:
        for row in csv.DictReader(seed_file):
            embedding = embed_text(row["text"])
            add_fact(row["text"], row["author"], "approved", embedding)


# ---------------------------------------------------------------------------
# Embeddings
# ---------------------------------------------------------------------------

# Load the embedding model once; it turns text into a vector of meaning.
embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)


def embed_text(text):
    """Turn text into a normalized float32 vector."""
    # Normalizing makes cosine similarity a simple dot product later.
    embedding = embedding_model.encode(text, normalize_embeddings=True)
    return embedding.astype(np.float32)


# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------

# Approved facts live in memory so each question doesn't hit the database.
# Row i of approved_embeddings belongs to approved_facts[i].
approved_facts = []
approved_embeddings = None


def add_to_memory(text, author, embedding):
    """Add one approved fact and its embedding to the in-memory index."""
    global approved_embeddings
    approved_facts.append({"text": text, "author": author})
    if approved_embeddings is None:
        approved_embeddings = np.array([embedding])
    else:
        approved_embeddings = np.vstack([approved_embeddings, embedding])


def load_approved_embeddings():
    """Load every approved fact's embedding from the database at startup."""
    for fact in get_facts_by_status("approved"):
        embedding = np.frombuffer(fact["embedding"], dtype=np.float32)
        add_to_memory(fact["text"], fact["author"], embedding)


def retrieve_top_facts(question_embedding):
    """Return the approved facts most similar to the question."""
    if approved_embeddings is None:
        return []
    # Vectors are normalized, so the dot product equals cosine similarity.
    similarities = approved_embeddings @ question_embedding
    best_indexes = np.argsort(similarities)[::-1][:TOP_FACTS_COUNT]
    top_facts = []
    for index in best_indexes:
        top_facts.append(approved_facts[index])
    return top_facts


# ---------------------------------------------------------------------------
# LLM call
# ---------------------------------------------------------------------------

def read_system_prompt():
    """Read the system prompt from PROMPT.md."""
    with open(PROMPT_PATH, encoding="utf-8") as prompt_file:
        return prompt_file.read()


def save_system_prompt(prompt_text):
    """Write a new system prompt to PROMPT.md."""
    with open(PROMPT_PATH, "w", encoding="utf-8") as prompt_file:
        prompt_file.write(prompt_text)


def build_user_message(facts, question):
    """Wrap the facts and question in tags so the LLM treats them as data."""
    lines = ["<facts>"]
    for fact in facts:
        lines.append(f"- {fact['text']} (submitted by {fact['author']})")
    lines.append("</facts>")
    lines.append("<question>")
    lines.append(question)
    lines.append("</question>")
    return "\n".join(lines)


def ask_llm(system_prompt, user_message):
    """Send the prompt to Qwen through Ollama and return its answer."""
    request_body = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "stream": False,
        "options": {"num_predict": MAX_RESPONSE_TOKENS},
    }
    try:
        response = requests.post(OLLAMA_URL, json=request_body, timeout=120)
    except requests.ConnectionError:
        return "Sorry, the chatbot can't reach Ollama. Is Ollama running?"
    if response.status_code != 200:
        return (f"Sorry, Ollama returned an error. "
                f"Did you run 'ollama pull {LLM_MODEL}'?")
    return response.json()["message"]["content"]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

# Maps each IP address to the times of its recent questions.
question_times_by_ip = {}


def is_rate_limited(ip_address):
    """Record a question and return True if this IP asked too many lately."""
    now = time.time()
    recent_times = []
    for asked_at in question_times_by_ip.get(ip_address, []):
        if now - asked_at < RATE_LIMIT_WINDOW_SECONDS:
            recent_times.append(asked_at)
    if len(recent_times) >= QUESTIONS_PER_MINUTE:
        question_times_by_ip[ip_address] = recent_times
        return True
    recent_times.append(now)
    question_times_by_ip[ip_address] = recent_times
    return False


def check_admin():
    """Return an error response if the admin password is wrong, else None."""
    if not ADMIN_PASSWORD:
        return Response("Set the ADMIN_PASSWORD environment variable "
                        "and restart the app to use the admin page.", 503)
    credentials = request.authorization
    if credentials is None or credentials.password != ADMIN_PASSWORD:
        # This header makes the browser show its own password prompt.
        return Response("Wrong admin password.", 401,
                        {"WWW-Authenticate": 'Basic realm="Admin"'})
    return None


@app.route("/", methods=["GET", "POST"])
def chat():
    """Show the chat page and answer a question with RAG."""
    question = ""
    answer = None
    top_facts = []
    error = None

    if request.method == "POST":
        question = request.form.get("question", "").strip()
        if not question:
            error = "Please type a question."
        elif len(question) > MAX_QUESTION_LENGTH:
            error = f"Questions can be at most {MAX_QUESTION_LENGTH} characters."
        elif is_rate_limited(request.remote_addr):
            error = (f"You can ask {QUESTIONS_PER_MINUTE} questions per "
                     f"minute. Please wait a moment.")
        else:
            # Step 3: embed the question
            question_embedding = embed_text(question)
            # Step 4: retrieve the most similar approved facts
            top_facts = retrieve_top_facts(question_embedding)
            # Step 5: send the system prompt, facts, and question to the LLM
            user_message = build_user_message(top_facts, question)
            # Step 6: the LLM answers and cites the authors it used
            answer = ask_llm(read_system_prompt(), user_message)

    return render_template(
        "chat.html",
        question=question,
        answer=answer,
        top_facts=top_facts,
        error=error,
        max_question_length=MAX_QUESTION_LENGTH,
    )


@app.route("/submit", methods=["GET", "POST"])
def submit():
    """Show the submit page and save a new fact as pending."""
    error = None
    message = None

    if request.method == "POST":
        text = request.form.get("text", "").strip()
        author = request.form.get("author", "").strip()
        if not text or not author:
            error = "Please fill in both the fact and your name."
        elif len(text) > MAX_FACT_LENGTH:
            error = f"Facts can be at most {MAX_FACT_LENGTH} characters."
        else:
            # Step 1: save the fact as pending until an admin approves it
            add_fact(text, author, "pending")
            message = "Thanks! Your fact is waiting for admin approval."

    return render_template(
        "submit.html",
        error=error,
        message=message,
        max_fact_length=MAX_FACT_LENGTH,
    )


@app.route("/admin")
def admin():
    """Show pending and rejected facts and the system prompt editor."""
    auth_error = check_admin()
    if auth_error:
        return auth_error
    return render_template(
        "admin.html",
        pending_facts=get_facts_by_status("pending"),
        rejected_facts=get_facts_by_status("rejected"),
        system_prompt=read_system_prompt(),
    )


@app.route("/admin/approve/<int:fact_id>", methods=["POST"])
def approve_fact(fact_id):
    """Approve a pending fact so the chatbot can use it."""
    auth_error = check_admin()
    if auth_error:
        return auth_error
    fact = get_fact(fact_id)
    if fact is not None and fact["status"] == "pending":
        # Step 2: embed the fact, save it as approved, and add it to memory
        embedding = embed_text(fact["text"])
        set_fact_status(fact_id, "approved", embedding)
        add_to_memory(fact["text"], fact["author"], embedding)
    return redirect("/admin")


@app.route("/admin/reject/<int:fact_id>", methods=["POST"])
def reject_fact(fact_id):
    """Reject a pending fact so it never reaches the chatbot."""
    auth_error = check_admin()
    if auth_error:
        return auth_error
    fact = get_fact(fact_id)
    if fact is not None and fact["status"] == "pending":
        set_fact_status(fact_id, "rejected")
    return redirect("/admin")


@app.route("/admin/prompt", methods=["POST"])
def update_prompt():
    """Save the edited system prompt to PROMPT.md."""
    auth_error = check_admin()
    if auth_error:
        return auth_error
    # Browsers send textarea line breaks as \r\n; store plain \n instead.
    prompt_text = request.form.get("system_prompt", "").replace("\r\n", "\n")
    save_system_prompt(prompt_text)
    return redirect("/admin")


if __name__ == "__main__":
    create_table()
    load_seed_facts()
    load_approved_embeddings()
    # 0.0.0.0 lets other machines on the local network reach the app.
    app.run(host="0.0.0.0", port=5000)
