---
title: 'From classic RAG to agentic RAG: when is the extra loop worth it?'
description: 'Classic RAG searches once and answers. Agentic RAG lets the model decide what to search and when to stop. What changes, what it costs, and how I choose between them.'
pubDate: 2026-12-22
lang: en
tags: ['RAG', 'LLM agents', 'Retrieval']
draft: false
---

A company has hundreds of documents and wants an assistant that answers questions about them. A language model alone can't do it, because it has never seen those documents. The usual answer is retrieval-augmented generation, or RAG: find the relevant passages first, then ask the model to answer using them.

The idea comes from [a 2020 paper](https://arxiv.org/abs/2005.11401) and it is still the right starting point. Lately, though, most of the discussion is about *agentic* RAG, where the model runs the search itself. The two are often presented as old and new. I find it more useful to see them as two designs with different costs.

## Classic RAG: one pass, fixed route

Classic RAG is a pipeline. Every question takes the same steps:

1. Split the documents into chunks and index them.
2. Search the index with the user's question.
3. Put the best chunks in the prompt.
4. Generate the answer.

It is easy to test, because you can check the search and the answer separately. Its cost is predictable too: one search and one model call for each question.

Its weakness is that there is only one attempt. If the question is vague, or if it needs two facts that live in different documents, the search may bring back the wrong chunks. The model has no way to notice and try again.

## Agentic RAG: search becomes a tool

In agentic RAG, search is a tool the model can call. The model reads the question, decides what to look for, looks at the results, and then either answers or searches again. The pattern behind many of these agents is [ReAct](https://arxiv.org/abs/2210.03629), which alternates reasoning steps with actions.

In simplified Python, the whole difference is a loop:

```python
def classic_rag(question):
    chunks = search(question)
    return generate(question, chunks)


def agentic_rag(question, max_steps=5):
    notes = []
    for _ in range(max_steps):
        step = decide(question, notes)  # search again, or answer?
        if step.action == "answer":
            return step.text
        notes += search(step.query)
    return "I could not find a reliable answer."
```

Two details in that loop matter. `max_steps` puts a ceiling on time and cost. The last line lets the assistant say that it doesn't know, which is better than a confident guess.

Once the model can call one tool, it can call others. That is often the real reason to choose an agent. The assistant I built for Molino Bertolo, a flour mill, works over 307 technical sheets and recipes. It answers questions, but it also recommends products and adds them to the cart. A fixed pipeline has no natural place for that last step.

## What the loop costs

Every extra step is another model call, so an agent is slower and more expensive. A 2026 study, [*Is Agentic RAG worth it?*](https://arxiv.org/html/2601.07711v1), compared an agent with an "enhanced" pipeline: classic RAG plus fixed steps for routing, query rewriting and re-ranking. Three of its results are worth knowing:

- **Rewriting the query:** the agent found somewhat better passages on average, because it could adapt each search.
- **Re-ranking the results:** the fixed pipeline won. Letting the agent search again did not make up for a dedicated re-ranking step.
- **Cost:** the agent was always the more expensive option, by up to 3.6 times.

Their conclusion is that neither design is better everywhere, and that a well-tuned pipeline can match an agent for less money.

## Fix the search first

Neither design can answer from a passage that the search never finds. Before adding a loop, I would check the search itself.

A common problem is relying on embeddings alone. They are good at meaning and weaker at exact strings such as product codes, function names or error numbers. Classic keyword search (BM25) has the opposite strengths, so combining the two covers more questions. [Anthropic's tests](https://www.anthropic.com/engineering/contextual-retrieval) measured this in 2024. Adding a short context to each chunk and combining embeddings with BM25 cut failed retrievals by 49%, and by 67% with re-ranking on top.

I used this hybrid approach in Strudel Assistant, which answers questions about a live-coding language for music. Function names have to match exactly, while questions like "how do I make this sound softer?" depend on meaning.

The same article makes another useful point: if all your material fits in about 200,000 tokens, roughly 500 pages, you may not need RAG at all. You can put everything in the prompt.

## How I choose

| Situation | Where I would start |
| --- | --- |
| A few hundred pages in total | No RAG: everything in the prompt |
| Direct questions, one document per answer | Classic RAG |
| Many codes, names or part numbers | Classic RAG with hybrid search |
| Questions that combine several documents | Agentic RAG with a step limit |
| The assistant must also do something | Agentic RAG with tools |

Whatever the row, I would begin with a small set of real questions and the answers you expect. Even thirty will show you the obvious failures. Without them, moving from a pipeline to an agent is a matter of taste, and the only thing you can be sure of is the higher bill.

Start with the simplest design that passes your questions. Add the loop when you can point to the ones it fails.
