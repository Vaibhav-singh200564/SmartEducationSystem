"""Google Gemini AI integration with deterministic educational fallbacks."""

import json
import re
from django.conf import settings


MODE_INSTRUCTIONS = {
    'explain': 'Provide a clear, beginner-friendly explanation using plain language and intuition.',
    'steps': 'Break down the solution or concept into numbered, easy-to-follow step-by-step reasoning.',
    'examples': 'Teach the concept through 2-3 concrete, relatable real-world examples and a quick self-check question.',
    'general': 'Answer accurately as an encouraging academic tutor with key takeaways and a short summary.',
}


def _get_gemini_client():
    api_key = getattr(settings, 'GEMINI_API_KEY', '').strip()
    if not api_key:
        return None
    try:
        from google import genai
        return genai.Client(api_key=api_key)
    except Exception:
        return None


def _build_study_fallback(question: str, subject: str, mode: str) -> str:
    clean_q = question.strip().rstrip('?')
    subj = subject.strip() or 'General Studies'
    q_lower = clean_q.lower()

    # Topic-aware hints for common academic questions
    concept_note = (
        f'In **{subj}**, understanding *"{clean_q}"* starts by breaking the topic into its core definition, '
        f'the underlying mechanism (how/why it works), and where it applies in practice.'
    )
    if any(k in q_lower for k in ('big o', 'complexity', 'algorithm', 'sort', 'search', 'recursion')):
        concept_note = (
            f'In **{subj}**, algorithm analysis measures how time or memory grows as input size `n` increases. '
            'For example, binary search halves the search space each step (`O(log n)`), whereas nested loops over `n` items scale as `O(n^2)`.'
        )
    elif any(k in q_lower for k in ('neural', 'machine learning', 'gradient', 'overfitting', 'regression', 'ai')):
        concept_note = (
            f'In **{subj}**, models learn patterns from training data by minimizing a loss function. '
            'Balancing bias and variance (via regularization, cross-validation, and clean features) prevents overfitting on unseen data.'
        )
    elif any(k in q_lower for k in ('django', 'sql', 'database', 'rest', 'api', 'http', 'orm')):
        concept_note = (
            f'In **{subj}**, structured data flows from client request -> validation -> ORM/SQL persistence -> JSON or HTML response. '
            'Normalizing tables with foreign keys keeps data consistent while indexes speed up lookups.'
        )
    elif any(k in q_lower for k in ('derivative', 'integral', 'matrix', 'probability', 'bayes', 'calculus')):
        concept_note = (
            f'In **{subj}**, start by identifying the known quantities, the rate of change or transformation rule, '
            'and verify units or boundary conditions at each step.'
        )

    if mode == 'steps':
        body = (
            f'### Step-by-Step Guide: {clean_q}\n\n'
            f'{concept_note}\n\n'
            '1. **Identify the Core Concept:** Write down the key terms and what outcome you want to find.\n'
            '2. **Break Down the Mechanism:** Trace how inputs transform into outputs one rule at a time.\n'
            '3. **Work a Small Case:** Test the idea on a tiny, concrete input before scaling up.\n'
            '4. **Check Edge Cases & Summary:** Verify boundary conditions and summarize the rule in one sentence.'
        )
    elif mode == 'examples':
        body = (
            f'### Concept & Examples: {clean_q}\n\n'
            f'{concept_note}\n\n'
            '- **Everyday Analogy:** Think of organizing a library shelf—having a clear index lets you jump straight to the right section instead of checking every book.\n'
            '- **Practical Application:** Apply the principle directly to a short 5-minute exercise from your current lesson.\n'
            '- **Self-Check:** Can you explain this idea in two sentences to a classmate without looking at notes?'
        )
    else:
        body = (
            f'### Simplified Explanation ({subj})\n\n'
            f'{concept_note}\n\n'
            '**Key Takeaways:**\n'
            '- Focus first on *why* the concept exists before memorizing formulas or syntax.\n'
            '- Connect this topic to your enrolled course lessons and test yourself with a practice quiz.\n'
            '- Ask a follow-up question with **"Step-by-Step"** or **"Examples"** mode for deeper practice.'
        )

    return (
        f'{body}\n\n'
        '> *Smart Offline Tutor Mode active (add a `GEMINI_API_KEY` in `.env` to enable live Google Gemini responses).*'
    )


def ask_study_assistant(question: str, subject: str = 'General Studies', mode: str = 'general', history=None):
    """Return `(answer_markdown, used_fallback)` using Gemini API or offline fallback."""
    client = _get_gemini_client()
    model_name = 'gemini-3.5-flash-lite'
    mode_hint = MODE_INSTRUCTIONS.get(mode, MODE_INSTRUCTIONS['general'])

    if client is not None:
        history_lines = []
        if history:
            for msg in history[-6:]:
                role_label = 'Student' if msg.sender == 'user' else 'Tutor'
                history_lines.append(f'{role_label}: {msg.content}')
        history_block = '\n'.join(history_lines)

        prompt = (
            'You are EduPulse AI, an expert, supportive academic tutor inside a Smart Education System.\n'
            f'Subject Context: {subject or "General Studies"}\n'
            f'Response Style: {mode_hint}\n'
            'Return a well-structured Markdown answer, not plain text. Use concise headings (##), bold labels, '
            'and bullet or numbered lists to organize every response. Start with a short direct answer, then '
            'include an Explanation section and a Key points section. Add an Example or Steps section when useful, '
            'and end with a one-sentence Summary. Use Markdown markers only for formatting; do not use decorative '
            'hashtags, asterisks, emojis, or colored text. Keep the answer focused and readable.\n\n'
        )
        if history_block:
            prompt += f'Recent Conversation:\n{history_block}\n\n'
        prompt += f'Student Question: {question}'

        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
            )
            text = (getattr(response, 'text', '') or '').strip()
            if text:
                return text, False
        except Exception as e:
            print(e)
            return " ", True

    return _build_study_fallback(question, subject, mode), True


def _extract_json_array(raw_text: str):
    """Extract a JSON array from model output safely."""
    cleaned = raw_text.strip()
    cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'\s*```$', '', cleaned)
    match = re.search(r'\[.*\]', cleaned, flags=re.DOTALL)
    if match:
        cleaned = match.group(0)
    data = json.loads(cleaned)
    if not isinstance(data, list):
        raise ValueError('Expected JSON list')
    return data


def _normalize_questions(raw_questions, default_topic: str):
    normalized = []
    for item in raw_questions:
        if not isinstance(item, dict):
            continue
        prompt = str(item.get('prompt', '')).strip()
        opt_a = str(item.get('option_a', '')).strip()
        opt_b = str(item.get('option_b', '')).strip()
        opt_c = str(item.get('option_c', '')).strip()
        opt_d = str(item.get('option_d', '')).strip()
        correct = str(item.get('correct_option', 'A')).strip().upper()[:1]
        if correct not in ('A', 'B', 'C', 'D'):
            correct = 'A'
        if not (prompt and opt_a and opt_b and opt_c and opt_d):
            continue
        normalized.append({
            'prompt': prompt,
            'option_a': opt_a,
            'option_b': opt_b,
            'option_c': opt_c,
            'option_d': opt_d,
            'correct_option': correct,
            'explanation': str(item.get('explanation', '')).strip() or 'Review the core concept from the lesson notes.',
            'topic_tag': str(item.get('topic_tag', default_topic)).strip() or default_topic,
        })
    return normalized


def _build_quiz_fallback(topic: str, source_text: str, num_questions: int, difficulty: str):
    """Generate structured 4-option MCQs from source text or topic heuristics."""
    clean_topic = (topic or 'Course Fundamentals').strip()
    sentences = [
        s.strip()
        for s in re.split(r'(?<=[.!?])\s+', (source_text or '').strip())
        if len(s.strip()) > 35
    ]

    templates = [
        {
            'prompt': f'Which statement best describes the primary purpose of {clean_topic}?',
            'option_a': f'It provides a structured framework to solve problems systematically in {clean_topic}.',
            'option_b': 'It eliminates the need to validate inputs or verify outputs.',
            'option_c': 'It can only be applied when no data or constraints exist.',
            'option_d': 'It replaces all foundational principles with random guesswork.',
            'correct_option': 'A',
            'explanation': f'{clean_topic} establishes systematic principles and repeatable methods for reliable problem solving.',
            'topic_tag': clean_topic,
        },
        {
            'prompt': f'When applying {clean_topic} ({difficulty} level), which practice leads to the most accurate results?',
            'option_a': 'Skipping problem decomposition and jumping straight to conclusions',
            'option_b': 'Breaking the problem into clear sub-components and validating each step',
            'option_c': 'Ignoring edge cases and boundary conditions',
            'option_d': 'Using inconsistent assumptions across steps',
            'correct_option': 'B',
            'explanation': 'Decomposing problems and validating intermediate results prevents compounding errors.',
            'topic_tag': clean_topic,
        },
        {
            'prompt': f'What is a common pitfall students should avoid when studying {clean_topic}?',
            'option_a': 'Testing concepts with small concrete examples',
            'option_b': 'Connecting theory to real-world use cases',
            'option_c': 'Memorizing surface syntax without understanding the underlying why',
            'option_d': 'Reviewing incorrect quiz answers with explanations',
            'correct_option': 'C',
            'explanation': 'Deep comprehension of underlying principles ensures you can adapt to unfamiliar problems.',
            'topic_tag': clean_topic,
        },
        {
            'prompt': f'Which approach best verifies mastery of {clean_topic}?',
            'option_a': 'Applying the concept to solve an unseen problem and explaining the reasoning',
            'option_b': 'Reading a heading once without attempting practice questions',
            'option_c': 'Avoiding feedback on assignments',
            'option_d': 'Relying solely on unverified shortcuts',
            'correct_option': 'A',
            'explanation': 'Active recall and solving novel problems confirm true conceptual mastery.',
            'topic_tag': clean_topic,
        },
        {
            'prompt': f'In a practical project involving {clean_topic}, what should happen before finalizing a solution?',
            'option_a': 'Remove all documentation and comments',
            'option_b': 'Evaluate performance, accuracy, and edge-case behavior',
            'option_c': 'Assume default settings satisfy every requirement',
            'option_d': 'Disable validation checks permanently',
            'correct_option': 'B',
            'explanation': 'Reviewing edge cases, accuracy, and efficiency ensures robust real-world outcomes.',
            'topic_tag': clean_topic,
        },
    ]

    # Incorporate material sentences into contextual questions when source_text is provided
    generated = []
    for idx in range(num_questions):
        if idx < len(sentences):
            fact = sentences[idx][:220]
            generated.append({
                'prompt': f'Based on the study material on {clean_topic}, which takeaway accurately reflects: "{fact}"?',
                'option_a': f'It highlights a core principle directly supporting {clean_topic}.',
                'option_b': f'It proves {clean_topic} is unrelated to practical problem solving.',
                'option_c': 'It states that verification and evidence are unnecessary.',
                'option_d': 'It contradicts the fundamental definition of the topic.',
                'correct_option': 'A',
                'explanation': f'The study notes explicitly emphasize this point under {clean_topic}.',
                'topic_tag': clean_topic,
            })
        else:
            generated.append(dict(templates[(idx - len(sentences)) % len(templates)]))

    return generated[:num_questions]


def generate_quiz_questions(topic: str, source_text: str = '', num_questions: int = 5, difficulty: str = 'intermediate'):
    """Generate MCQ dicts via Gemini API, or structured offline fallback if unavailable."""
    num_questions = max(1, min(int(num_questions or 5), 15))
    client = _get_gemini_client()
    model_name = getattr(settings, 'GEMINI_MODEL', 'gemini-2.5-flash') or 'gemini-2.5-flash'

    if client is not None:
        context_section = f'\nReference Study Material:\n{source_text[:6000]}\n' if source_text.strip() else ''
        prompt = (
            f'Generate exactly {num_questions} {difficulty}-level multiple-choice questions on the topic "{topic}".\n'
            f'{context_section}\n'
            'Return ONLY a valid JSON array where each element is an object with these exact keys:\n'
            '- "prompt": clear question text\n'
            '- "option_a": first choice\n'
            '- "option_b": second choice\n'
            '- "option_c": third choice\n'
            '- "option_d": fourth choice\n'
            '- "correct_option": one of "A", "B", "C", or "D"\n'
            '- "explanation": concise 1-2 sentence explanation of why the correct option is right\n'
            '- "topic_tag": short sub-topic label (2-4 words)\n'
        )
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
            )
            raw_text = (getattr(response, 'text', '') or '').strip()
            parsed = _extract_json_array(raw_text)
            normalized = _normalize_questions(parsed, topic)
            if normalized:
                return normalized[:num_questions], False
        except Exception:
            pass

    return _build_quiz_fallback(topic, source_text, num_questions, difficulty), True
