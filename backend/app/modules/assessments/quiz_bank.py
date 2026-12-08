"""Curated Scenario-Based Skill Quiz Bank (18 Tracks across IT, Core Engineering & Business/Aptitude)."""
from typing import Any, Dict, List, Optional

from app.modules.assessments.quiz_bank_business import BUSINESS_TRACK_BANKS
from app.modules.assessments.quiz_bank_core import CORE_TRACK_BANKS
from app.modules.assessments.quiz_bank_extra_business import EXTRA_BUSINESS_QUESTIONS
from app.modules.assessments.quiz_bank_extra_core import EXTRA_CORE_QUESTIONS
from app.modules.assessments.quiz_bank_extra_it import EXTRA_IT_QUESTIONS
from app.modules.assessments.quiz_bank_levels import DIFFICULTY_QUIZ_BANKS

PASS_THRESHOLD_PERCENT = 60.0

QUIZ_ALIASES: Dict[str, str] = {
    "python-backend": "python",
    "react-nextjs": "react",
}

QUIZ_BANK: List[Dict[str, Any]] = [
    {
        "quiz_id": "python",
        "title": "Python",
        "skill": "Python",
        "description": "Async I/O, memory behavior, concurrency, data structures, and backend Python patterns.",
        "questions": [
            {
                "id": "py-q1",
                "topic": "Functions & Mutability",
                "question": "A teammate defines `def add_tag(tag, tags=[]): tags.append(tag); return tags`. Calling `add_tag('api')` then `add_tag('sql')` returns `['api', 'sql']` on the second call. Why?",
                "options": [
                    "Python caches the return value of every function automatically",
                    "Default mutable arguments are evaluated once at function definition time and shared across calls",
                    "Lists in Python are globally scoped unless marked local",
                    "append() always mutates caller variables by reference across modules",
                ],
                "answer_index": 1,
                "explanation": "Default arguments in Python are bound once when `def` executes, not per call. Using `tags=None` and initializing `tags = []` inside the function prevents state leaking between calls.",
            },
            {
                "id": "py-q2",
                "topic": "Async & Concurrency",
                "question": "Your FastAPI async endpoint calls `time.sleep(2)` directly inside `async def fetch_data()`. What happens under concurrent user load?",
                "options": [
                    "It spawns a new OS thread automatically per coroutine",
                    "It raises a RuntimeError before sending any response",
                    "It blocks the event loop thread, stalling all other concurrent coroutines for 2 seconds",
                    "FastAPI moves `time.sleep` into a background Celery worker automatically",
                ],
                "answer_index": 2,
                "explanation": "`time.sleep()` is a synchronous blocking call that freezes the single asyncio event loop thread. Use `await asyncio.sleep(2)` or offload blocking I/O to a threadpool.",
            },
            {
                "id": "py-q3",
                "topic": "Generators & Memory",
                "question": "You need to process a 4 GB CSV log file line by line to count error codes without running out of RAM. Which approach is best?",
                "options": [
                    "Load the entire file with `file.readlines()` and slice chunks",
                    "Stream lines lazily with a generator (`for line in file:` or `yield`)",
                    "Convert every line to a tuple inside a list comprehension first",
                    "Read the file into a Python set of strings before filtering",
                ],
                "answer_index": 1,
                "explanation": "Iterating over a file object or using `yield` streams one line at a time in O(1) memory, whereas `readlines()` and list comprehensions load the full 4 GB into RAM.",
            },
            {
                "id": "py-q4",
                "topic": "GIL & Parallelism",
                "question": "A Python service spends 95% of its time running heavy pure-Python matrix math and image pixel loops on an 8-core server. How do you utilize all 8 CPU cores?",
                "options": [
                    "Use `threading.Thread` with 8 threads",
                    "Wrap the loop in `async def` and `asyncio.gather`",
                    "Use `multiprocessing` / `ProcessPoolExecutor` (or vectorized C extensions like NumPy)",
                    "Increase `sys.setrecursionlimit()`",
                ],
                "answer_index": 2,
                "explanation": "Because CPython's GIL allows only one thread to execute Python bytecode at a time, CPU-bound Python work needs separate processes (`multiprocessing`) or native C extensions that release the GIL.",
            },
            {
                "id": "py-q5",
                "topic": "Data Structures",
                "question": "You need to check whether each incoming `user_id` exists in a collection of 500,000 blocked IDs inside a hot loop. Which structure gives O(1) average lookup?",
                "options": [
                    "Python `list` with `in`",
                    "Python `tuple` sorted alphabetically",
                    "Python `set`",
                    "Nested list of pairs",
                ],
                "answer_index": 2,
                "explanation": "Membership tests (`x in collection`) are O(n) on lists/tuples because they scan sequentially, whereas hash-backed `set` and `dict` lookups average O(1).",
            },
            {
                "id": "py-q6",
                "topic": "Decorators",
                "question": "After adding a custom `@log_timing` decorator to FastAPI route handlers, OpenAPI docs show the wrapper name `'wrapper'` instead of each route's name and docstring. What fixes this?",
                "options": [
                    "Annotating the wrapper with `@staticmethod`",
                    "Decorating the inner `wrapper` function with `@functools.wraps(func)`",
                    "Calling `del wrapper.__name__` before returning",
                    "Using `lambda` instead of `def wrapper`",
                ],
                "answer_index": 1,
                "explanation": "`@functools.wraps(func)` copies `__name__`, `__doc__`, annotations, and `__wrapped__` from the original function onto the wrapper so frameworks inspect routes accurately.",
            },
            {
                "id": "py-q7",
                "topic": "Context Managers",
                "question": "Why should database connections or file handles be opened with `with open(...) as f:` instead of manually calling `f.close()` at the bottom?",
                "options": [
                    "Context managers automatically encrypt the file bytes",
                    "The `__exit__` hook guarantees cleanup runs even if an exception is raised midway",
                    "`with` executes file I/O on a separate GPU thread",
                    "Manual `close()` only flushes buffers on Windows, not Linux",
                ],
                "answer_index": 1,
                "explanation": "A context manager guarantees `__exit__()` runs when exiting the block—whether normally or via an exception—preventing leaked file descriptors and DB connections.",
            },
            {
                "id": "py-q8",
                "topic": "Copying & References",
                "question": "`cfg2 = cfg1.copy()` is used on `cfg1 = {'db': {'host': 'localhost'}}`. Changing `cfg2['db']['host'] = 'prod'` also changes `cfg1['db']['host']`. Why?",
                "options": [
                    "`dict.copy()` creates a shallow copy that shares references to nested mutable dicts",
                    "Nested dictionaries are immutable singletons in Python",
                    "Assignment to dict keys always mutates all dicts with the same keys",
                    "Python strings trigger copy-on-write across modules",
                ],
                "answer_index": 0,
                "explanation": "`.copy()` performs a shallow copy: outer keys are duplicated, but nested mutable objects (`cfg1['db']`) still point to the same dict in memory unless `copy.deepcopy()` is used.",
            },
            {
                "id": "py-q9",
                "topic": "Exception Handling",
                "question": "What is the key difference between `except Exception:` and a bare `except:` in production code?",
                "options": [
                    "Bare `except:` cannot catch `ValueError` or `KeyError`",
                    "Bare `except:` also swallows `KeyboardInterrupt`, `SystemExit`, and `CancelledError`, masking shutdown signals",
                    "`except Exception:` logs stack traces automatically without a logger",
                    "There is no difference in Python 3",
                ],
                "answer_index": 1,
                "explanation": "`KeyboardInterrupt` and `SystemExit` inherit from `BaseException`, not `Exception`. A bare `except:` catches them and can prevent clean process termination.",
            },
            {
                "id": "py-q10",
                "topic": "Iteration & Dictionaries",
                "question": "How do you safely group items by category into lists without triggering `KeyError` on unseen keys?",
                "options": [
                    "`groups[cat].append(item)` directly inside a try-less loop",
                    "Use `collections.defaultdict(list)` or `groups.setdefault(cat, []).append(item)`",
                    "Convert the dictionary keys to a frozen set first",
                    "Use `dict.fromkeys(categories, [])` so all keys share one default list",
                ],
                "answer_index": 1,
                "explanation": "`defaultdict(list)` (or `setdefault(cat, [])`) initializes a new list per key safely. Note that `dict.fromkeys(keys, [])` shares a single list reference across every key.",
            },
        ],
    },
    {
        "quiz_id": "sql",
        "title": "SQL",
        "skill": "SQL",
        "description": "Joins, NULL semantics, window functions, indexing, locking, and query optimization.",
        "questions": [
            {
                "id": "sql-q1",
                "topic": "Joins & NULL Filtering",
                "question": "You write `SELECT u.id, o.id FROM users u LEFT JOIN orders o ON u.id = o.user_id WHERE o.status = 'PAID'`. What happens to users with zero orders?",
                "options": [
                    "They appear with `o.id` as NULL",
                    "They are excluded because `WHERE o.status = 'PAID'` fails when `o.status` is NULL",
                    "The query raises a NULL constraint error",
                    "They appear twice in the result set",
                ],
                "answer_index": 1,
                "explanation": "Filtering a nullable column from the right table inside `WHERE` turns a `LEFT JOIN` into an effective `INNER JOIN`. Put `AND o.status = 'PAID'` in the `ON` clause to keep users without paid orders.",
            },
            {
                "id": "sql-q2",
                "topic": "Window Functions",
                "question": "Two candidates tie for the highest score (95), and the next score is 90. Which window function assigns `1, 1, 2` without skipping rank 2?",
                "options": ["`ROW_NUMBER()`", "`RANK()`", "`DENSE_RANK()`", "`NTILE(2)`"],
                "answer_index": 2,
                "explanation": "`ROW_NUMBER()` assigns unique numbers (`1, 2, 3`), `RANK()` leaves gaps after ties (`1, 1, 3`), and `DENSE_RANK()` assigns consecutive ranks without gaps (`1, 1, 2`).",
            },
            {
                "id": "sql-q3",
                "topic": "Indexes",
                "question": "A table has a composite B-tree index on `(user_id, created_at)`. Which query CANNOT efficiently use this index for a fast index seek?",
                "options": [
                    "`WHERE user_id = 42 AND created_at >= '2026-01-01'`",
                    "`WHERE user_id = 42`",
                    "`WHERE created_at >= '2026-01-01'` (without `user_id`)",
                    "`WHERE user_id = 42 ORDER BY created_at DESC`",
                ],
                "answer_index": 2,
                "explanation": "B-tree composite indexes follow the leftmost-prefix rule: filtering on `created_at` alone skips the leading `user_id` column, usually forcing a full table/index scan.",
            },
            {
                "id": "sql-q4",
                "topic": "Aggregations",
                "question": "What is the key difference between `WHERE` and `HAVING` in a grouped SQL query?",
                "options": [
                    "`WHERE` runs before `GROUP BY` on individual rows; `HAVING` filters groups after aggregation",
                    "`HAVING` can only compare string columns",
                    "`WHERE` can filter `COUNT(*) > 5` directly without grouping",
                    "`HAVING` executes before `FROM` and `JOIN`",
                ],
                "answer_index": 0,
                "explanation": "`WHERE` filters raw rows prior to grouping (which reduces work early), whereas `HAVING` evaluates aggregate conditions (like `COUNT(*) > 3`) after `GROUP BY`.",
            },
            {
                "id": "sql-q5",
                "topic": "Concurrency & Locking",
                "question": "Two checkout requests simultaneously read `balance = 1` for the same user and both deduct 1 credit. Which PostgreSQL pattern prevents this double-spend race condition?",
                "options": [
                    "Read the row with `SELECT DISTINCT`",
                    "Lock the row inside a transaction using `SELECT balance FROM wallets WHERE user_id = $1 FOR UPDATE` (or atomic conditional `UPDATE ... WHERE balance >= 1`)",
                    "Use `ORDER BY balance DESC LIMIT 1`",
                    "Run two separate autocommit `SELECT` queries before `UPDATE`",
                ],
                "answer_index": 1,
                "explanation": "`SELECT ... FOR UPDATE` acquires a row-level lock until commit/rollback, serializing concurrent updates on the same wallet row (an atomic `UPDATE ... WHERE balance >= 1` works too).",
            },
            {
                "id": "sql-q6",
                "topic": "NULL Semantics",
                "question": "Why does `SELECT * FROM jobs WHERE id NOT IN (SELECT job_id FROM hidden_jobs)` unexpectedly return 0 rows if `hidden_jobs.job_id` contains even a single `NULL`?",
                "options": [
                    "`NOT IN` converts NULLs into empty strings",
                    "In SQL three-valued logic, comparing `id != NULL` yields `UNKNOWN`, making the whole `NOT IN` expression `UNKNOWN`",
                    "Subqueries inside `NOT IN` cannot return more than 100 rows",
                    "SQL rejects subqueries referencing different tables",
                ],
                "answer_index": 1,
                "explanation": "`x NOT IN (a, NULL)` evaluates to `x != a AND x != NULL`, which is `UNKNOWN` (falsy in `WHERE`). Using `NOT EXISTS` or filtering `WHERE job_id IS NOT NULL` avoids this trap.",
            },
            {
                "id": "sql-q7",
                "topic": "COUNT & NULLs",
                "question": "An `applications` table has 100 rows, and 25 rows have `interview_date IS NULL`. What do `COUNT(*)` and `COUNT(interview_date)` return?",
                "options": [
                    "Both return 100",
                    "`COUNT(*)` returns 100; `COUNT(interview_date)` returns 75",
                    "`COUNT(*)` returns 75; `COUNT(interview_date)` returns 25",
                    "Both return 75",
                ],
                "answer_index": 1,
                "explanation": "`COUNT(*)` counts every row in the group including NULLs, while `COUNT(column)` counts only non-NULL values in that column.",
            },
            {
                "id": "sql-q8",
                "topic": "Pagination",
                "question": "Why does `OFFSET 100000 LIMIT 20` become slow on large job feeds, and how do high-scale APIs fix it?",
                "options": [
                    "SQL refuses `OFFSET` above 10,000 rows",
                    "The database must scan and discard 100,000 rows; keyset/cursor pagination (`WHERE id < last_seen_id LIMIT 20`) jumps directly via index",
                    "`LIMIT` disables primary key indexes automatically",
                    "Replacing `LIMIT` with `GROUP BY` makes offset instantaneous",
                ],
                "answer_index": 1,
                "explanation": "Large `OFFSET` forces the engine to walk past all skipped rows. Keyset pagination (`WHERE (created_at, id) < (...) ORDER BY created_at DESC, id DESC LIMIT 20`) uses the index in O(log n) time.",
            },
            {
                "id": "sql-q9",
                "topic": "Query Optimization",
                "question": "An API endpoint loads 50 jobs in 1 query and then runs 50 separate `SELECT * FROM companies WHERE id = ?` queries in a loop. What is this anti-pattern called?",
                "options": [
                    "Cartesian explosion",
                    "The N+1 query problem (fixed via a `JOIN` or batched `IN (...)` preload)",
                    "Dirty read anomaly",
                    "Hash collision",
                ],
                "answer_index": 1,
                "explanation": "Executing one parent query followed by N child queries creates excessive network round-trips. Using a SQL `JOIN` or eager batch loading (`WHERE id IN (...)`) collapses it to 1–2 queries.",
            },
            {
                "id": "sql-q10",
                "topic": "Query Execution Order",
                "question": "Why does `SELECT price * 1.18 AS total FROM invoices WHERE total > 1000` fail with `column \"total\" does not exist`?",
                "options": [
                    "Floating-point multiplication is disallowed in `WHERE`",
                    "`WHERE` is evaluated before `SELECT` aliases exist in SQL's logical execution order",
                    "Aliases require `AS 'total'` in single quotes",
                    "`FROM` must follow `WHERE` in PostgreSQL",
                ],
                "answer_index": 1,
                "explanation": "SQL evaluates `FROM`/`JOIN` -> `WHERE` -> `GROUP BY` -> `HAVING` -> `SELECT` -> `ORDER BY`. Column aliases created in `SELECT` are visible in `ORDER BY`, not `WHERE` (unless wrapped in a CTE/subquery).",
            },
        ],
    },
    {
        "quiz_id": "dsa",
        "title": "DSA",
        "skill": "DSA",
        "description": "Complexity analysis, hashing, sliding window, binary search, graphs, heaps, and DP.",
        "questions": [
            {
                "id": "dsa-q1",
                "topic": "Hash Maps",
                "question": "Given an unsorted array of N integers and target `T`, what is the optimal time/space complexity to find two indices whose values sum to `T`?",
                "options": [
                    "O(n^2) time, O(n) space",
                    "O(n) average time and O(n) space using a hash map storing `value -> index`",
                    "O(log n) time, O(1) space without sorting",
                    "O(n log n) time only if numbers are positive",
                ],
                "answer_index": 1,
                "explanation": "Scanning once while storing seen elements in a hash map lets you check `(T - num) in seen` in O(1) average time, giving O(n) total time and O(n) space.",
            },
            {
                "id": "dsa-q2",
                "topic": "Sliding Window",
                "question": "You want the length of the longest substring without repeating characters in a string of length N. Which technique achieves O(n) time?",
                "options": [
                    "Generate all substrings and check uniqueness — O(n^3)",
                    "Dynamic two-pointer sliding window tracking each character's last seen index in a map",
                    "Sorting the string characters alphabetically first",
                    "Depth-first search across all character pairs",
                ],
                "answer_index": 1,
                "explanation": "A sliding window expands `right` and jumps `left = max(left, last_seen[ch] + 1)` whenever a duplicate appears, visiting each index at most once in O(n) time.",
            },
            {
                "id": "dsa-q3",
                "topic": "Binary Search",
                "question": "A sorted array of 10 million timestamps has been rotated at an unknown pivot. How fast can you search for a target timestamp without linear scanning?",
                "options": [
                    "O(n) because rotation breaks binary search completely",
                    "O(log n) using modified binary search by checking which half around `mid` is sorted",
                    "O(sqrt(n)) via jump search",
                    "O(n log n) because you must re-sort first",
                ],
                "answer_index": 1,
                "explanation": "In a rotated sorted array, at least one half (`[low..mid]` or `[mid..high]`) is always strictly sorted, allowing you to discard half the array each step in O(log n).",
            },
            {
                "id": "dsa-q4",
                "topic": "Linked Lists",
                "question": "How can you detect whether a singly linked list has a cycle using O(1) extra memory?",
                "options": [
                    "Store visited node references in a hash set",
                    "Floyd's Tortoise and Hare: advance `slow` by 1 step and `fast` by 2 steps; they meet iff a cycle exists",
                    "Reverse the list and check if tail equals head",
                    "Count nodes up to 1,000,000 iterations",
                ],
                "answer_index": 1,
                "explanation": "A hash set uses O(n) space, whereas slow/fast pointers use only two pointer variables (O(1) space) and are guaranteed to collide inside any cycle.",
            },
            {
                "id": "dsa-q5",
                "topic": "Graphs",
                "question": "You need the minimum number of hops between two users in an unweighted social network graph. Which traversal guarantees the shortest path?",
                "options": [
                    "Depth-First Search (DFS)",
                    "Breadth-First Search (BFS) using a FIFO queue",
                    "Topological sort",
                    "Union-Find alone",
                ],
                "answer_index": 1,
                "explanation": "BFS explores vertices level by level (distance 1, then 2, then 3...), so the first time it reaches the target node in an unweighted graph, the path is guaranteed to be shortest.",
            },
            {
                "id": "dsa-q6",
                "topic": "Heaps / Priority Queues",
                "question": "You need the Top 10 highest-scoring jobs from a stream of 1,000,000 job scores without sorting all 1M items. What is the cleanest structure?",
                "options": [
                    "A min-heap of size K=10 (evicting the smallest whenever size exceeds 10) — O(N log K)",
                    "A max-heap sorting every insert with bubble sort — O(N^2)",
                    "A binary search tree without balancing",
                    "A FIFO queue of size 10",
                ],
                "answer_index": 0,
                "explanation": "Maintaining a min-heap of size K keeps the Kth largest element at the root. Each of the N items takes O(log K) worst-case work and only O(K) memory.",
            },
            {
                "id": "dsa-q7",
                "topic": "Stacks",
                "question": "Which data structure validates nested brackets like `\"{[()]}\"` in O(n) time?",
                "options": [
                    "Min-heap",
                    "LIFO Stack pushing opening brackets and popping/matching closing brackets",
                    "Circular queue",
                    "Adjacency matrix",
                ],
                "answer_index": 1,
                "explanation": "A stack naturally enforces Last-In, First-Out nesting order so every closing bracket must match the most recently opened unmatched bracket.",
            },
            {
                "id": "dsa-q8",
                "topic": "LRU Cache Design",
                "question": "What combination gives an LRU Cache both O(1) `get(key)` and O(1) `put(key, value)` with eviction of the least recently used entry?",
                "options": [
                    "Array + Binary Search",
                    "Hash Map (`key -> node`) combined with a Doubly Linked List tracking recency order",
                    "Trie + Stack",
                    "Min-Heap only",
                ],
                "answer_index": 1,
                "explanation": "The hash map locates any node in O(1), and the doubly linked list lets you unlink and move a node to the front—or pop the tail LRU node—in O(1).",
            },
            {
                "id": "dsa-q9",
                "topic": "Intervals",
                "question": "Given meeting intervals like `[[1,4], [2,5], [7,9]]`, what is the standard first step to merge overlapping intervals in O(n log n)?",
                "options": [
                    "Sort intervals by duration descending",
                    "Sort intervals by start time ascending, then merge if `next.start <= current.end`",
                    "Build a segment tree of length 10^9",
                    "Run BFS over all pairs",
                ],
                "answer_index": 1,
                "explanation": "Sorting by start time ensures any interval overlapping the active merged interval appears immediately next in a single O(n) pass.",
            },
            {
                "id": "dsa-q10",
                "topic": "Dynamic Programming",
                "question": "Naive recursive Fibonacci takes O(2^n) time, whereas memoized DP runs in O(n). Why does DP help here?",
                "options": [
                    "DP converts recursion into binary search",
                    "The problem has overlapping subproblems whose computed results can be cached and reused",
                    "Python executes cached dicts on the GPU",
                    "Memoization eliminates base cases",
                ],
                "answer_index": 1,
                "explanation": "Because `fib(k)` is recomputed exponentially many times in naive recursion, caching each state once reduces total unique subproblems from O(2^n) to O(n).",
            },
        ],
    },
    {
        "quiz_id": "aiml",
        "title": "AI / ML",
        "skill": "AI/ML",
        "description": "Data leakage, evaluation metrics, bias-variance, embeddings, and RAG systems.",
        "questions": [
            {
                "id": "ai-q1",
                "topic": "Data Leakage",
                "question": "You fit `StandardScaler().fit_transform(X)` on the full dataset BEFORE splitting into train and test sets. Why is your test score misleading?",
                "options": [
                    "StandardScaler drops categorical columns silently",
                    "Test set mean and variance leaked into training preprocessing, causing optimistic evaluation",
                    "train_test_split reverses scaling automatically",
                    "Scaling only affects tree models, not linear models",
                ],
                "answer_index": 1,
                "explanation": "Always split first, then `.fit()` scalers/imputers only on `X_train` (ideally inside a scikit-learn `Pipeline`) and `.transform()` `X_test` to avoid data leakage.",
            },
            {
                "id": "ai-q2",
                "topic": "Imbalanced Classification",
                "question": "On a fraud dataset where 99% of transactions are legitimate and 1% are fraud, a dummy model predicting 'Not Fraud' always scores 99% accuracy. Which metrics should you inspect instead?",
                "options": [
                    "Mean Squared Error (MSE)",
                    "Precision, Recall, F1-score, and Precision-Recall AUC on the minority class",
                    "R-squared (R^2)",
                    "Training accuracy after 1 epoch",
                ],
                "answer_index": 1,
                "explanation": "Accuracy hides minority-class failures under heavy class imbalance. Precision, Recall, F1, and PR-AUC directly measure how well fraud cases are caught without flooding false positives.",
            },
            {
                "id": "ai-q3",
                "topic": "Bias vs Variance",
                "question": "Your neural network gets 99.4% accuracy on training data but only 62% on validation data. What is happening and what helps?",
                "options": [
                    "Underfitting (high bias) — increase model depth and train longer",
                    "Overfitting (high variance) — add more diverse data, dropout, L2 regularization, or early stopping",
                    "Learning rate is exactly zero",
                    "Validation set has too few classes",
                ],
                "answer_index": 1,
                "explanation": "A large gap between train and validation performance indicates overfitting (high variance). Regularization, dropout, early stopping, simpler capacity, or more training data helps generalization.",
            },
            {
                "id": "ai-q4",
                "topic": "RAG Chunking",
                "question": "In a Retrieval-Augmented Generation (RAG) PDF assistant, answers frequently miss sentences that span page or paragraph borders. What chunking adjustment fixes this?",
                "options": [
                    "Set chunk size to 10 characters with zero overlap",
                    "Use semantic/fixed chunks (e.g., 400–800 tokens) with ~10–20% sliding overlap between consecutive chunks",
                    "Strip all whitespace and punctuation before indexing",
                    "Store only the first page of each PDF",
                ],
                "answer_index": 1,
                "explanation": "Adding chunk overlap preserves context continuity across split boundaries so relevant facts spanning two chunks are still retrieved intact.",
            },
            {
                "id": "ai-q5",
                "topic": "Hallucination Control",
                "question": "Your RAG chatbot still invents numbers that are NOT in the retrieved resume or JD chunks. Which two engineering controls reduce hallucinations most reliably?",
                "options": [
                    "Increase `temperature` to 1.5 and remove retrieved context",
                    "Use low temperature (0.0–0.3), instruct strict grounding ('cite only provided context or say unknown'), and validate critical outputs",
                    "Switch cosine similarity to Euclidean distance without prompts",
                    "Disable max_tokens completely",
                ],
                "answer_index": 1,
                "explanation": "Lower temperature reduces random sampling, explicit grounding rules constrain generation to retrieved facts, and deterministic post-checks catch unverified claims.",
            },
            {
                "id": "ai-q6",
                "topic": "Two-Stage Retrieval",
                "question": "Why do production search/matching pipelines pair a fast Bi-Encoder (e.g., BGE embeddings) with a slower Cross-Encoder on top-K results?",
                "options": [
                    "Bi-Encoders cannot compute vectors for English text",
                    "Bi-Encoders scale across millions of items via vector search; Cross-Encoders inspect full query-document token attention on the top 20–50 candidates for much higher ranking precision",
                    "Cross-Encoders compress vectors to 4 dimensions",
                    "Running two models avoids storing a database",
                ],
                "answer_index": 1,
                "explanation": "Precomputing Bi-Encoder embeddings gives fast O(log N) ANN recall, while Cross-Encoder reranking scores candidate pairs jointly for accurate top-K ordering.",
            },
            {
                "id": "ai-q7",
                "topic": "Unsupervised Learning",
                "question": "Feature A ranges from `0` to `1` and Feature B (salary) ranges from `300,000` to `2,000,000`. What happens in K-Means clustering if you do not scale features?",
                "options": [
                    "K-Means ignores Feature B automatically",
                    "Euclidean distance is dominated completely by Feature B's larger numeric scale",
                    "K-Means switches to cosine distance",
                    "Scaling makes centroids diverge infinitely",
                ],
                "answer_index": 1,
                "explanation": "K-Means relies on Euclidean distance; unscaled large-magnitude features drown out small-range features unless standardized first.",
            },
            {
                "id": "ai-q8",
                "topic": "Ensemble Methods",
                "question": "How do Random Forest (bagging) and Gradient Boosted Trees (e.g., XGBoost) differ in how they build trees?",
                "options": [
                    "Random Forest trains independent deep trees in parallel on bootstrap samples; Boosting builds trees sequentially, each correcting prior residual errors",
                    "Random Forest is linear; XGBoost only clusters unlabeled data",
                    "Boosting drops features randomly and never adjusts weights",
                    "They are identical algorithms with different library names",
                ],
                "answer_index": 0,
                "explanation": "Bagging averages independent trees to reduce variance in parallel, whereas boosting sequentially fits new trees on errors to reduce bias.",
            },
            {
                "id": "ai-q9",
                "topic": "Cross-Validation",
                "question": "Why should you use `StratifiedKFold` instead of plain `KFold` for a multi-class classification problem with unequal class counts?",
                "options": [
                    "It trains 10x faster on GPUs",
                    "Each fold preserves roughly the same class distribution as the overall dataset",
                    "It deletes rare classes automatically",
                    "It prevents overfitting by freezing weights",
                ],
                "answer_index": 1,
                "explanation": "Plain random KFold can leave rare classes missing from a validation fold; StratifiedKFold maintains class proportions in every split.",
            },
            {
                "id": "ai-q10",
                "topic": "Cosine Similarity",
                "question": "When comparing normalized embedding vectors `A` and `B`, what does a cosine similarity close to `1.0` mean?",
                "options": [
                    "The two texts are opposite in meaning",
                    "The vectors point in nearly the same semantic direction",
                    "Both texts have identical character lengths",
                    "The dot product is zero (orthogonal)",
                ],
                "answer_index": 1,
                "explanation": "Cosine similarity measures the angle between two vectors: `1.0` means aligned direction (high semantic similarity), `0` means orthogonal/unrelated, and `-1` means opposite.",
            },
        ],
    },
    {
        "quiz_id": "react",
        "title": "React",
        "skill": "React",
        "description": "Hooks, rendering lifecycle, Next.js App Router, state management, and performance.",
        "questions": [
            {
                "id": "re-q1",
                "topic": "Keys & Reconciliation",
                "question": "A dynamic list of editable comment inputs uses `key={index}`. When you delete the first comment, the second comment's typed draft moves into the wrong row. Why?",
                "options": [
                    "React deletes state from all inputs whenever an array shrinks",
                    "Using array index as `key` shifts remaining items onto previous indices, causing React to reuse stale component state across rows",
                    "Arrays in JavaScript are immutable inside JSX",
                    "Inputs must use `useRef` instead of `key`",
                ],
                "answer_index": 1,
                "explanation": "React matches component instances by `key`. Stable unique IDs (`key={item.id}`) keep each item tied to its own state when items are inserted, reordered, or deleted.",
            },
            {
                "id": "re-q2",
                "topic": "Hooks & Closures",
                "question": "Inside `useEffect(..., [])`, `setInterval(() => setCount(count + 1), 1000)` gets stuck at `1` instead of counting `1, 2, 3...`. What fixes it cleanly?",
                "options": [
                    "Adding `window.location.reload()` inside the interval",
                    "Using the functional updater `setCount(prev => prev + 1)` (and returning `() => clearInterval(id)` cleanup)",
                    "Replacing `useState` with a normal `let count = 0` variable",
                    "Removing the dependency array entirely without cleanup",
                ],
                "answer_index": 1,
                "explanation": "Because `[]` captures initial `count = 0` in a closure, `count + 1` stays `1`. Functional updates `prev => prev + 1` always read the latest queued state.",
            },
            {
                "id": "re-q3",
                "topic": "Async Effects",
                "question": "A search box fires `fetch('/api/jobs?q=' + query)` on every keystroke. Fast typing causes an older slower response to overwrite the newer search results. How do you prevent this race condition?",
                "options": [
                    "Wrap `fetch` in `JSON.stringify`",
                    "Cancel stale requests in `useEffect` cleanup using `AbortController` (or an `ignore` boolean flag)",
                    "Store results in `sessionStorage` before fetching",
                    "Use `useMemo` around the `fetch` call",
                ],
                "answer_index": 1,
                "explanation": "Passing `controller.signal` to `fetch` and calling `controller.abort()` (plus checking an `active` flag) in cleanup ensures outdated responses never overwrite newer state.",
            },
            {
                "id": "re-q4",
                "topic": "Derived State",
                "question": "You have `items` state and want `filteredItems` matching `searchText`. Should you keep `filteredItems` in a second `useState` synced by `useEffect`?",
                "options": [
                    "Yes, React requires `useEffect` for all filtering",
                    "No — compute `filteredItems` directly during render (or via `useMemo` if expensive) to avoid extra render passes and stale sync bugs",
                    "Yes, using `localStorage` as a bridge",
                    "Only if `items` has fewer than 10 objects",
                ],
                "answer_index": 1,
                "explanation": "Values derivable from existing props or state should be computed during render, eliminating redundant state variables and extra effect-triggered re-renders.",
            },
            {
                "id": "re-q5",
                "topic": "Next.js App Router",
                "question": "When building a Next.js App Router page, when MUST you add `'use client'` at the top of a file?",
                "options": [
                    "Every single file inside `src/app/`",
                    "Only when the component uses client-side hooks (`useState`, `useEffect`), browser APIs (`window`, `localStorage`), or event handlers like `onClick`",
                    "Only on files importing CSS",
                    "Only when fetching JSON from PostgreSQL directly",
                ],
                "answer_index": 1,
                "explanation": "Next.js App Router components are Server Components by default; `'use client'` marks client boundaries needed for React hooks, DOM events, and browser APIs.",
            },
            {
                "id": "re-q6",
                "topic": "Refs vs State",
                "question": "You want to store a mutable timer ID (`clearTimeout`) without triggering a UI re-render when the ID updates. Which hook fits best?",
                "options": ["`useState`", "`useRef`", "`useReducer`", "`useContext`"],
                "answer_index": 1,
                "explanation": "`useRef` holds a mutable `.current` value across renders without causing re-renders when `.current` changes.",
            },
            {
                "id": "re-q7",
                "topic": "Context Performance",
                "question": "Putting frequently changing `mousePosition` alongside `authUser` in a single React Context causes the entire sidebar and navbar to re-render 60 times a second. How do you fix this?",
                "options": [
                    "Split fast-changing state into its own focused context/store (e.g., Zustand selector) separate from `authUser`",
                    "Wrap every `<div>` in `ErrorBoundary`",
                    "Replace JSX with `document.getElementById`",
                    "Move `authUser` into CSS variables",
                ],
                "answer_index": 0,
                "explanation": "Every consumer of a Context re-renders whenever its value object changes. Splitting contexts or using selector-based stores isolates high-frequency updates.",
            },
            {
                "id": "re-q8",
                "topic": "State Immutability",
                "question": "Inside a click handler you write `items.push(newItem); setItems(items);` and the UI does not update. Why?",
                "options": [
                    "`.push()` returns the wrong length in React",
                    "Mutating the array in place keeps the exact same object reference (`Object.is(prev, next) === true`), so React bails out of re-rendering",
                    "`setItems` only works with strings",
                    "Arrays require `setTimeout` before `setState`",
                ],
                "answer_index": 1,
                "explanation": "React compares state references with `Object.is`. Always pass a new array (`setItems(prev => [...prev, newItem])`) so React detects the update.",
            },
            {
                "id": "re-q9",
                "topic": "Controlled Forms",
                "question": "What makes a `<textarea>` a controlled component in React?",
                "options": [
                    "Setting `defaultValue` and reading `ref.current.value` on submit",
                    "Binding both `value={text}` and `onChange={(e) => setText(e.target.value)}` to React state",
                    "Adding `required` and `maxLength` attributes",
                    "Wrapping it in a `<Card>` component",
                ],
                "answer_index": 1,
                "explanation": "A controlled input derives its displayed value from React state (`value`) and updates state via `onChange`, making React the single source of truth.",
            },
            {
                "id": "re-q10",
                "topic": "Error Resilience",
                "question": "One widget on a dashboard throws a runtime error while formatting malformed API data. How do you prevent the entire dashboard screen from turning blank?",
                "options": [
                    "Ignore all HTTP errors silently in `fetch`",
                    "Wrap isolated UI sections in a React Error Boundary (or Next.js `error.tsx`) plus defensive data checks",
                    "Call `useEffect` inside an `if` statement",
                    "Disable strict mode in `next.config.js`",
                ],
                "answer_index": 1,
                "explanation": "An Error Boundary catches rendering errors in its child tree and renders a graceful fallback UI while keeping the rest of the page working.",
            },
        ],
    },
    {
        "quiz_id": "qa",
        "title": "QA & Testing",
        "skill": "QA & Testing",
        "description": "Test design techniques, API & UI automation, flakiness, triage, and CI quality gates.",
        "questions": [
            {
                "id": "qa-q1",
                "topic": "Test Design Techniques",
                "question": "An assessment pass threshold accepts integer scores from `60` to `100` inclusive. Applying Boundary Value Analysis, which test inputs target the pass/fail edge most effectively?",
                "options": [
                    "`0, 50, 75`",
                    "`59, 60, 61, 99, 100, 101`",
                    "`10, 20, 30, 40`",
                    "`65, 80, 95`",
                ],
                "answer_index": 1,
                "explanation": "Off-by-one bugs (`>` vs `>=`) occur at boundaries. Testing right below, on, and above lower/upper boundaries (`59, 60, 61` and `99, 100, 101`) catches edge errors quickly.",
            },
            {
                "id": "qa-q2",
                "topic": "Smoke vs Regression",
                "question": "A hotfix was just deployed to production to fix login token refresh. What should run FIRST within 3 minutes before a full overnight test run?",
                "options": [
                    "A 6-hour exhaustive cross-browser UI sweep",
                    "A focused Smoke & Sanity suite verifying critical paths (health check, login/refresh, primary workflows)",
                    "Manual pixel-by-pixel font inspection across 40 pages",
                    "Load testing at 50,000 concurrent users",
                ],
                "answer_index": 1,
                "explanation": "Sanity/Smoke tests rapidly verify that the fixed area and critical app flows work without obvious breakage before investing time in full regression.",
            },
            {
                "id": "qa-q3",
                "topic": "Flaky E2E Automation",
                "question": "Your Playwright/Selenium UI test passes locally 9/10 times but fails intermittently in CI right after clicking Submit. The script uses `time.sleep(2)` before reading the toast. Why?",
                "options": [
                    "CSS animations disable DOM selectors permanently",
                    "Hard-coded `sleep()` races against variable CI network/render speed; explicit condition waits (`expect(locator).toBeVisible()`) fix flakiness",
                    "CI machines lack JavaScript support",
                    "Running tests in headless mode always drops clicks",
                ],
                "answer_index": 1,
                "explanation": "Fixed sleeps waste time when fast and fail under CI load spikes. Explicit auto-retrying waits wait only until the target DOM/network condition becomes true.",
            },
            {
                "id": "qa-q4",
                "topic": "Test Pyramid",
                "question": "A team has 400 slow browser E2E tests and 0 unit/API tests, taking 90 minutes per PR. According to the Testing Pyramid, how should the suite be balanced?",
                "options": [
                    "Double the browser E2E tests to 800",
                    "Keep a wide base of fast Unit & API integration tests for logic/contracts, and reserve E2E tests for key end-to-end user journeys",
                    "Remove all automated assertions and rely only on manual QA",
                    "Test database queries only inside UI screenshots",
                ],
                "answer_index": 1,
                "explanation": "Unit and API tests run in milliseconds/seconds and pinpoint exact failures; fewer targeted E2E tests verify full-stack wiring without CI bottlenecks.",
            },
            {
                "id": "qa-q5",
                "topic": "API Testing",
                "question": "When testing `POST /api/v1/assessments/submit` for an unauthenticated caller, returning `200 OK` with `{error: 'login'}` violates REST conventions. What status code and checks belong in your API test?",
                "options": [
                    "`401 Unauthorized` (or `403`), plus response JSON schema validation and ensuring no assessment row was written to DB",
                    "`201 Created` with empty body",
                    "`500 Internal Server Error`",
                    "`302` redirect to Google",
                ],
                "answer_index": 0,
                "explanation": "Good API tests assert HTTP semantics (`401` for missing auth, `400/422` for bad payloads), strict response schema, and side effects (no DB mutation on failure).",
            },
            {
                "id": "qa-q6",
                "topic": "Severity vs Priority",
                "question": "The company logo typo `'Job36O'` appears on the public landing header before a major launch, while a rare admin CSV export crashes only when exporting >50,000 legacy rows. How are Severity and Priority rated?",
                "options": [
                    "Logo typo: Low Severity / High Priority; Rare crash: High Severity / Lower immediate Priority (or schedule fix safely)",
                    "Both must always have identical Severity and Priority",
                    "Crashes are always Low Severity if they happen on admin pages",
                    "Typos are always High Severity crashes",
                ],
                "answer_index": 0,
                "explanation": "Severity reflects technical impact on system behavior (crash = High, typo = Low), whereas Priority reflects business urgency to fix.",
            },
            {
                "id": "qa-q7",
                "topic": "Test Isolation",
                "question": "Test B passes when run alone (`pytest test_b.py`), but fails when run right after Test A. What is the most likely root cause?",
                "options": [
                    "Python runs tests in alphabetical order in reverse",
                    "Shared mutable state (leaked DB rows, env vars, or global mocks) from Test A pollutes Test B",
                    "Pytest caches failed outputs forever",
                    "Async functions cannot coexist in one folder",
                ],
                "answer_index": 1,
                "explanation": "Order-dependent failures happen when tests share database state or global singletons without proper fixture setup/teardown isolation (e.g., per-test DB/transaction).",
            },
            {
                "id": "qa-q8",
                "topic": "Defect Reporting",
                "question": "Which information makes a bug ticket immediately actionable for a developer without back-and-forth questions?",
                "options": [
                    "`Login broken please fix asap`",
                    "Environment/browser, exact reproduction steps, sample input, expected vs. actual result, and API status/console error logs",
                    "Only a cropped screenshot of the button",
                    "A list of unrelated feature requests",
                ],
                "answer_index": 1,
                "explanation": "Reproducible steps, expected vs. actual output, environment details, and error/network logs cut triage time dramatically.",
            },
            {
                "id": "qa-q9",
                "topic": "Mocking External Services",
                "question": "Your backend integrates with Stripe and Groq APIs. Why should unit/PR CI tests mock external HTTP calls instead of hitting live paid APIs on every commit?",
                "options": [
                    "To make unit tests deterministic, fast, free of network flakiness, and independent of external rate limits/secrets",
                    "Because Python cannot make HTTPS requests in tests",
                    "Mocking automatically deploys code to production",
                    "Mocks verify third-party SLA uptime",
                ],
                "answer_index": 0,
                "explanation": "Mocking external APIs prevents rate-limit flakes, secret exposure in PRs, and slow builds—complemented by occasional staging/sandbox contract checks.",
            },
            {
                "id": "qa-q10",
                "topic": "Regression Strategy",
                "question": "A pull request modifies the shared JWT `get_current_user` dependency. Beyond auth unit tests, what should regression testing cover?",
                "options": [
                    "Only the CSS color variables",
                    "All protected feature endpoints (resumes, coaching, assessments, billing) for both valid and expired/missing tokens",
                    "Only the `/healthz` endpoint",
                    "Deleting old tests so CI stays green",
                ],
                "answer_index": 1,
                "explanation": "Changes to shared security dependencies affect every protected route; regression must verify both authenticated success and unauthorized rejection across dependent modules.",
            },
        ],
    },
    {
        "quiz_id": "devops",
        "title": "DevOps",
        "skill": "DevOps & Cloud",
        "description": "Docker optimization, CI/CD pipelines, health probes, secrets, scaling, and deployments.",
        "questions": [
            {
                "id": "do-q1",
                "topic": "Docker Layer Caching",
                "question": "Every single 1-line Python edit forces Docker to reinstall all 50 pip dependencies from scratch (taking 4 minutes). How do you fix your `Dockerfile`?",
                "options": [
                    "Put `COPY . .` on the first line before `RUN pip install`",
                    "Copy `requirements.txt` and run `pip install` BEFORE `COPY . .` so Docker reuses the cached dependency layer when code changes",
                    "Disable Docker build cache with `--no-cache`",
                    "Install packages inside `CMD` on every container boot",
                ],
                "answer_index": 1,
                "explanation": "Docker invalidates all subsequent layers once a layer changes. Installing dependencies before copying app source keeps the pip layer cached across code edits.",
            },
            {
                "id": "do-q2",
                "topic": "Multi-Stage Builds",
                "question": "Your Next.js or Python Docker image is 1.8 GB because it still includes `gcc`, dev headers, and `.next/cache`. What solves this cleanly?",
                "options": [
                    "Zip the container filesystem at runtime",
                    "Use a multi-stage `Dockerfile`: build artifacts/wheels in a builder stage and copy only runtime files into a slim final image",
                    "Run `chmod 777` on `/app`",
                    "Store `node_modules` inside PostgreSQL",
                ],
                "answer_index": 1,
                "explanation": "Multi-stage builds discard compilers, dev tools, and build caches from the final image, cutting image size, pull time, and attack surface.",
            },
            {
                "id": "do-q3",
                "topic": "Health vs Readiness Probes",
                "question": "In Kubernetes/ECS, how should `/healthz` (liveness) differ from `/readyz` (readiness)?",
                "options": [
                    "`/healthz` checks whether the process itself is alive (avoiding heavy external DB calls that cause restart storms); `/readyz` checks DB/Redis readiness before routing traffic",
                    "Both should restart the database if one user gets a 404",
                    "`/readyz` is only for static CSS files",
                    "Liveness should return 500 whenever traffic is idle",
                ],
                "answer_index": 0,
                "explanation": "If `/healthz` fails on temporary DB blips, orchestrators restart healthy containers repeatedly. `/readyz` safely pulls pods out of load balancer rotation until dependencies recover.",
            },
            {
                "id": "do-q4",
                "topic": "Secrets Management",
                "question": "A developer accidentally committed `.env` with `GROQ_API_KEY` and `JWT_SECRET_KEY` to a public repo, then deleted it in the next commit. What MUST happen next?",
                "options": [
                    "Nothing, the latest commit removed it",
                    "Rotate/revoke all exposed keys immediately (and purge Git history if needed), because old commits remain readable",
                    "Rename `.env` to `.env.txt`",
                    "Only change the `.gitignore` file",
                ],
                "answer_index": 1,
                "explanation": "Committed secrets stay in Git history and automated scanners scrape pushes within seconds. Deleting a file in a later commit does not revoke compromised credentials.",
            },
            {
                "id": "do-q5",
                "topic": "Stateless Horizontal Scaling",
                "question": "You scale a backend from 1 container to 3 containers behind a load balancer, and users start losing uploaded PDFs and in-memory sessions on every second request. Why?",
                "options": [
                    "HTTP load balancers encrypt POST bodies differently",
                    "Local container disk (`./uploads`) and in-memory dicts aren't shared across replicas; state must live in shared S3/R2 storage and Redis/PostgreSQL",
                    "Docker containers cannot serve more than 1 user",
                    "TLS certificates block file uploads on replicas",
                ],
                "answer_index": 1,
                "explanation": "Horizontally scaled apps must be stateless: persist sessions/caches in Redis, data in PostgreSQL, and uploaded files in shared object storage (S3/R2).",
            },
            {
                "id": "do-q6",
                "topic": "CI/CD Pipelines",
                "question": "What is the best order of stages in a fast, safe CI/CD pipeline before deploying to production?",
                "options": [
                    "Deploy to prod -> run unit tests -> lint code",
                    "Lint/type-check -> unit/integration tests -> build container image -> deploy to staging/smoke test -> promote to production",
                    "Manual FTP upload -> run tests locally after users report bugs",
                    "Build image -> delete failing tests -> deploy",
                ],
                "answer_index": 1,
                "explanation": "Failing fast on cheap checks (lint, types, tests) stops broken builds early, while staging smoke checks verify container startup before production traffic switches.",
            },
            {
                "id": "do-q7",
                "topic": "Deployment Strategies",
                "question": "You want to release a risky matching algorithm change to only 5% of production users first, watch error rates, and roll back instantly if latency spikes. Which strategy fits?",
                "options": [
                    "Big-bang downtime maintenance deploy",
                    "Canary deployment with metrics monitoring and traffic shifting",
                    "SSH into one server and edit code live",
                    "Recreate strategy terminating all pods first",
                ],
                "answer_index": 1,
                "explanation": "Canary releases expose a small traffic percentage to the new version while monitoring error rates/latency, limiting blast radius before full rollout.",
            },
            {
                "id": "do-q8",
                "topic": "Resource Limits & OOM",
                "question": "A container loading a large PyTorch embedding model suddenly terminates with exit code `137` (`OOMKilled`). What does exit code 137 mean?",
                "options": [
                    "Port 8000 is already in use",
                    "The container exceeded its memory limit (`SIGKILL`) and was terminated by the Linux OOM killer",
                    "Python syntax error on line 137",
                    "SSL certificate expired",
                ],
                "answer_index": 1,
                "explanation": "Exit code 137 (`128 + 9 SIGKILL`) commonly signals an Out-Of-Memory kill; inspect model footprint/worker count and size memory requests/limits appropriately.",
            },
            {
                "id": "do-q9",
                "topic": "Reverse Proxy & TLS",
                "question": "Why do production deployments usually place Nginx, Caddy, or a Cloud Load Balancer in front of FastAPI (`uvicorn`) and Next.js?",
                "options": [
                    "FastAPI cannot return JSON without Nginx",
                    "To handle TLS/HTTPS termination, gzip/HTTP2, static caching, rate limiting, and clean path routing (`/api/*` vs `/*`)",
                    "To compile TypeScript inside Nginx",
                    "Because Docker requires 3 proxies per port",
                ],
                "answer_index": 1,
                "explanation": "A reverse proxy offloads TLS certificates, buffering against slow clients, rate-limiting, compression, and unified origin routing.",
            },
            {
                "id": "do-q10",
                "topic": "Observability",
                "question": "Users report 'checkout feels slow sometimes', and logs only show `200 OK` without timing or request IDs. What triad completes production observability?",
                "options": [
                    "Screenshots, print statements, and email alerts",
                    "Structured Logs (with request/correlation IDs), Metrics (latency p95/error rate), and Distributed Traces",
                    "Only CPU % graphs",
                    "Disabling access logs to save disk space",
                ],
                "answer_index": 1,
                "explanation": "Metrics reveal *when/where* p95 latency spikes, distributed traces pinpoint *which* DB/API span took time, and correlation-ID logs show *why*.",
            },
        ],
    },
    {
        "quiz_id": "java",
        "title": "Java",
        "skill": "Java",
        "description": "Collections, equals/hashCode, JVM memory, Streams, concurrency, and Spring Boot.",
        "questions": [
            {
                "id": "jv-q1",
                "topic": "equals & hashCode",
                "question": "You override `equals()` on a `Candidate` class to compare `email`, put a `Candidate` into a `HashSet`, and check `set.contains(new Candidate(email))` — it returns `false`. Why?",
                "options": [
                    "`HashSet` does not support custom objects",
                    "`hashCode()` was not overridden alongside `equals()`, so the two equal objects land in different hash buckets",
                    "`String.equals` compares object memory addresses",
                    "`HashSet` requires implementing `Serializable`",
                ],
                "answer_index": 1,
                "explanation": "Equal objects MUST produce identical `hashCode()` values. Always override `hashCode()` whenever you override `equals()` (or use Java `record`).",
            },
            {
                "id": "jv-q2",
                "topic": "Strings & Memory",
                "question": "A loop runs 50,000 times concatenating CSV rows using `result += row + \"\\n\";`. Why does CPU & GC spike, and what fixes it?",
                "options": [
                    "`String` is mutable and expands locks on every append",
                    "`String` is immutable, so `+=` allocates O(n^2) intermediate String objects; use `StringBuilder` for O(n) appending",
                    "Java converts `+=` into reflection calls",
                    "Use `==` instead of `+=`",
                ],
                "answer_index": 1,
                "explanation": "Because `String` is immutable, repeated concatenation inside a loop copies the entire accumulated string on each iteration; `StringBuilder` appends into a resizable char buffer in O(n) amortized time.",
            },
            {
                "id": "jv-q3",
                "topic": "Collections Performance",
                "question": "You have 100,000 records that are frequently accessed by random index `list.get(i)` and iterated sequentially, with rare inserts only at the end. Which `List` performs better?",
                "options": [
                    "`LinkedList`, because it uses O(1) contiguous memory",
                    "`ArrayList`, thanks to O(1) indexed access and CPU cache locality",
                    "`Vector`, because synchronized locks double throughput",
                    "`Stack`, because it skips bounds checking",
                ],
                "answer_index": 1,
                "explanation": "`ArrayList` backs elements in a contiguous array with O(1) random access and excellent cache locality, whereas `LinkedList` incurs pointer-chasing O(n) lookups and higher per-node memory.",
            },
            {
                "id": "jv-q4",
                "topic": "Concurrency",
                "question": "Multiple HTTP request threads concurrently read and update a shared in-memory `HashMap`. What can happen in production, and what is the drop-in fix?",
                "options": [
                    "`HashMap` is not thread-safe (data loss/corrupted size/`ConcurrentModificationException`); replace it with `ConcurrentHashMap`",
                    "`HashMap` automatically locks every key cleanly",
                    "Switch to `ArrayList` of entries",
                    "Mark the map variable `transient`",
                ],
                "answer_index": 0,
                "explanation": "`ConcurrentHashMap` provides thread-safe concurrent reads and bucket-level write synchronization (plus atomic `computeIfAbsent`) without locking the entire map like `Hashtable`.",
            },
            {
                "id": "jv-q5",
                "topic": "Resource Management",
                "question": "How does `try (Connection conn = ds.getConnection()) { ... }` prevent database connection leaks if an exception occurs?",
                "options": [
                    "Java disables exceptions inside `try` parentheses",
                    "Any `AutoCloseable` declared in try-with-resources has `.close()` invoked automatically when leaving the block, even on exceptions",
                    "The garbage collector closes connections immediately at zero latency",
                    "It retries the SQL statement 3 times automatically",
                ],
                "answer_index": 1,
                "explanation": "Try-with-resources compiles into deterministic `finally` cleanup calling `close()` cleanly on all declared `AutoCloseable` resources.",
            },
            {
                "id": "jv-q6",
                "topic": "Java Streams",
                "question": "When is the `.filter()` and `.map()` code inside a Java `Stream` actually executed?",
                "options": [
                    "Immediately when `.filter()` is called",
                    "Lazily only when a terminal operation (like `.toList()`, `.collect()`, `.count()`, or `.findFirst()`) is invoked",
                    "Once per second on a daemon thread",
                    "At compile time via bytecode inlining",
                ],
                "answer_index": 1,
                "explanation": "Intermediate Stream operations (`filter`, `map`, `sorted`) are lazy and build a pipeline; execution and short-circuiting occur only when a terminal operation triggers evaluation.",
            },
            {
                "id": "jv-q7",
                "topic": "Spring Transactions",
                "question": "In Spring Boot, a `@Service` method annotated with `@Transactional` throws a **checked** `IOException` midway after inserting a row. By default, does the transaction roll back?",
                "options": [
                    "Yes, `@Transactional` rolls back on every Throwable automatically",
                    "No — Spring rolls back by default only on unchecked `RuntimeException` and `Error` unless `rollbackFor = Exception.class` is specified",
                    "Yes, if PostgreSQL is used",
                    "`@Transactional` never rolls back inserts, only deletes",
                ],
                "answer_index": 1,
                "explanation": "Spring's default `@Transactional` rollback policy triggers on `RuntimeException` and `Error`. Add `rollbackFor = Exception.class` when checked exceptions should abort the transaction.",
            },
            {
                "id": "jv-q8",
                "topic": "Optional Best Practices",
                "question": "Which `Optional<User>` pattern defeats the safety purpose of `Optional` and risks `NoSuchElementException`?",
                "options": [
                    "`userOpt.orElseThrow(() -> new NotFoundException())`",
                    "`userOpt.get()` called blindly without `.isPresent()`, or returning `null` from a method typed `Optional<User>`",
                    "`userOpt.map(User::getEmail).orElse(\"unknown\")`",
                    "`userOpt.isEmpty()` early return",
                ],
                "answer_index": 1,
                "explanation": "Calling `.get()` unchecked throws `NoSuchElementException` just like NPEs, and returning `null` from an `Optional`-returning method breaks caller expectations (`Optional.empty()` should be used).",
            },
            {
                "id": "jv-q9",
                "topic": "JVM Memory",
                "question": "Where are local primitive variables (`int count = 5`) and object references stored vs. the actual instantiated objects (`new Resume()`)?",
                "options": [
                    "Both primitives and objects live exclusively in Stack",
                    "Local primitives and references live on each thread's Stack frame; object instances live on the shared Heap",
                    "Objects live in CPU L1 registers forever; primitives live on Heap",
                    "Both live in Metaspace",
                ],
                "answer_index": 1,
                "explanation": "Each thread has its own Stack for method frames and local variables/references, while `new` objects are allocated on the shared Heap managed by the Garbage Collector.",
            },
            {
                "id": "jv-q10",
                "topic": "Dependency Inversion",
                "question": "Your `ResumeService` directly instantiates `new S3StorageClient()` inside its constructor, making local unit testing painful. What clean Java/Spring fix resolves this?",
                "options": [
                    "Make `S3StorageClient` all `public static` methods",
                    "Depend on a `StorageProvider` interface and inject implementations via constructor injection (mock in tests, S3/local in prod)",
                    "Catch `ClassNotFoundException` in unit tests",
                    "Put AWS credentials inside `ResumeService.java`",
                ],
                "answer_index": 1,
                "explanation": "Programming to an interface with constructor injection decouples business logic from infrastructure and lets tests swap in fast fake/local implementations cleanly.",
            },
        ],
    },
]


def _apply_extra_questions() -> None:
    """Append the +5 curated questions per track x difficulty cleanly once at import time."""
    for track in QUIZ_BANK:
        qid = track["quiz_id"]
        extra = EXTRA_IT_QUESTIONS.get(qid) or {}
        base_med = track.get("questions") or []
        extra_med = extra.get("medium") or []
        if len(base_med) == 10 and extra_med:
            track["questions"] = [*base_med, *extra_med]

        lvl_map = DIFFICULTY_QUIZ_BANKS.get(qid) or {}
        for lvl in ("easy", "hard"):
            base_lvl = lvl_map.get(lvl) or []
            extra_lvl = extra.get(lvl) or []
            if len(base_lvl) == 10 and extra_lvl:
                lvl_map[lvl] = [*base_lvl, *extra_lvl]

    for group, extra_src in (
        (CORE_TRACK_BANKS, EXTRA_CORE_QUESTIONS),
        (BUSINESS_TRACK_BANKS, EXTRA_BUSINESS_QUESTIONS),
    ):
        for track in group:
            qid = track["quiz_id"]
            extra = extra_src.get(qid) or {}
            levels = track.get("levels") or {}
            for lvl in ("easy", "medium", "hard"):
                base_lvl = levels.get(lvl) or []
                extra_lvl = extra.get(lvl) or []
                if len(base_lvl) == 10 and extra_lvl:
                    levels[lvl] = [*base_lvl, *extra_lvl]


_apply_extra_questions()


ALL_QUIZ_BANKS: List[Dict[str, Any]] = [
    *[{"stream": "it", **q} for q in QUIZ_BANK],
    *CORE_TRACK_BANKS,
    *BUSINESS_TRACK_BANKS,
]


def resolve_quiz_by_id(quiz_id: str) -> Optional[Dict[str, Any]]:
    """Find a quiz definition by canonical or legacy alias quiz_id across all streams."""
    normalized = QUIZ_ALIASES.get((quiz_id or "").strip().lower(), (quiz_id or "").strip().lower())
    return next((q for q in ALL_QUIZ_BANKS if q["quiz_id"] == normalized), None)


def resolve_quiz_questions(quiz_id: str, difficulty: str = "medium") -> List[Dict[str, Any]]:
    """Return the 15 curated questions for a track at easy, medium, or hard level."""
    quiz = resolve_quiz_by_id(quiz_id)
    if not quiz:
        return []
    level = (difficulty or "medium").strip().lower()
    if level not in ("easy", "medium", "hard"):
        level = "medium"

    # Core Engineering and Business banks store all 3 levels under "levels"
    if isinstance(quiz.get("levels"), dict):
        level_qs = quiz["levels"].get(level) or quiz["levels"].get("medium")
        if level_qs:
            return level_qs

    if level in ("easy", "hard"):
        level_qs = (DIFFICULTY_QUIZ_BANKS.get(quiz["quiz_id"]) or {}).get(level)
        if level_qs:
            return level_qs
    return quiz.get("questions") or []
