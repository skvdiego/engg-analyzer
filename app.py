import os
import sqlite3

from flask import Flask, g, render_template
from flask import request, redirect, url_for
from dotenv import load_dotenv
from google import genai

load_dotenv()

app = Flask(__name__)
DATABASE = "quant.db"


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(error):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    db = get_db()
    with open('schema.sql') as f:
        db.executescript(f.read())

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


def analyze_question_llm(question_text):
    prompt = f"""
You are analyzing an engineering interview question.

Given the question below:
1. Estimate its difficulty as Easy, Medium, or Hard.
2. Identify the main concepts tested.
3. List prerequisite topics someone should study.
4. Briefly explain why the answer to this questionpr.

Return your response in this exact format:
Difficulty:
Concepts:
Prerequisites:
Explanation:

Ensure that you DO NOT deviate from this format. Do not give bullet points or extra spaces. Ensure correct capitalization.

If the question fed below is NOT relavent to the field of mathematics, statistics, engineering, finance - return all responses as 'N/A'

Question:
{question_text}
"""
    # using model gemini-2.5 flash to analyse difficulty level.
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )

    return response.text.strip()

def parse_analysis(text):
    data = {
        "difficulty": "Not detected",
        "concepts": "Not available",
        "prerequisites": "Not available",
        "explanation": "Not available"
    }

    lines = text.splitlines()
    current = None

    for line in lines:
        line = line.strip()

        if line.lower().startswith("difficulty:"):
            data["difficulty"] = line.split(":", 1)[1].strip()
            current = None

        elif line.lower().startswith("concepts:"):
            data["concepts"] = line.split(":", 1)[1].strip()
            current = "concepts"

        elif line.lower().startswith("prerequisites:"):
            data["prerequisites"] = line.split(":", 1)[1].strip()
            current = "prerequisites"

        elif line.lower().startswith("explanation:"):
            data["explanation"] = line.split(":", 1)[1].strip()
            current = "explanation"

        elif current and line:
            data[current] += " " + line

    return data



@app.route("/")
def index():
    return render_template("index.html")

@app.route("/analyze", methods=["POST"])
def analyze():
    question = request.form.get("question")

    if not question:
        return redirect(url_for("index"))

    analysis_text = analyze_question_llm(question)
    analysis = parse_analysis(analysis_text)

    db = get_db()
    cursor = db.cursor()

    cursor.execute(
        """
        INSERT INTO questions (question, difficulty, concepts, prerequisites, explanation)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            question,
            analysis["difficulty"],
            analysis["concepts"],
            analysis["prerequisites"],
            analysis["explanation"],
        )
    )

    db.commit()
    qid = cursor.lastrowid

    return redirect(url_for("result", id=qid))

@app.route("/history")
def history():
    db = get_db()
    questions = db.execute(
        "SELECT * FROM questions ORDER BY created_at DESC"
    ).fetchall()

    return render_template("history.html", questions=questions)

@app.route("/delete/<int:id>", methods=["POST"])
def delete(id):
    db = get_db()
    db.execute("DELETE FROM questions WHERE id = ?", (id,))
    db.commit()
    return redirect(url_for("history"))


@app.route("/clear", methods=["POST"])
def clear():
    db = get_db()
    db.execute("DELETE FROM questions")
    db.commit()
    return redirect(url_for("history"))


@app.route("/result/<int:id>")
def result(id):
    db = get_db()
    question = db.execute(
        "SELECT * FROM questions WHERE id = ?", (id,)
    ).fetchone()

    return render_template("result.html", question=question)



