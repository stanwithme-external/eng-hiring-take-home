#!/usr/bin/env python3
"""
Seed the local SQLite database with users, posts, and series for visualization.
Run from repo root: python backend/scripts/seed_data.py
Or from backend: python scripts/seed_data.py
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Add backend to path so we can import app
backend = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.security import get_password_hash
from app.models.user import User
from app.models.post import Post
from app.models.series import Series
from app.core.database import Base

# Use sync SQLite for script (same DB file as async app)
DB_PATH = backend / "scheduler.db"
DATABASE_URL = f"sqlite:///{DB_PATH}"


def get_or_create_user(session, email, full_name, hashed_pw):
    user = session.query(User).filter(User.email == email).first()
    if not user:
        user = User(email=email, hashed_password=hashed_pw, full_name=full_name)
        session.add(user)
        session.commit()
        session.refresh(user)
    return user


def create_post(session, owner_id, title, platform, status, scheduled_at=None):
    post = Post(
        title=title,
        platform=platform,
        scheduled_at=scheduled_at,
        status=status,
        owner_id=owner_id,
    )
    session.add(post)
    session.commit()
    session.refresh(post)
    return post


def create_series(session, owner_id, name, platform, on_failure, post_ids):
    posts = session.query(Post).filter(Post.id.in_(post_ids)).all()
    start_date = min(p.scheduled_at for p in posts)
    s = Series(
        name=name,
        platform=platform,
        start_date=start_date,
        on_failure=on_failure,
        owner_id=owner_id,
    )
    session.add(s)
    session.commit()
    session.refresh(s)
    for p in posts:
        p.series_id = s.id
    session.commit()
    return s


def main():
    engine = create_engine(DATABASE_URL, echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    hashed = get_password_hash("password123")
    now = datetime.utcnow()

    # ── Users ──
    alice = get_or_create_user(session, "alice@example.com", "Alice Creator", hashed)
    bob = get_or_create_user(session, "bob@example.com", "Bob Maker", hashed)
    charlie = get_or_create_user(session, "charlie@example.com", "Charlie Scheduler", hashed)

    # ── Alice: Launch series + standalone posts showing constraints ──

    # Series 1: Product Launch Week (Twitter, daily, pause on failure)
    a_tw1 = create_post(session, alice.id, "Teaser: Something big is coming", "twitter", "scheduled", now + timedelta(days=2, hours=9))
    a_tw2 = create_post(session, alice.id, "Announcement: Introducing our new feature", "twitter", "scheduled", now + timedelta(days=3, hours=9))
    a_tw3 = create_post(session, alice.id, "Deep dive: How it works", "twitter", "scheduled", now + timedelta(days=4, hours=9))
    a_tw4 = create_post(session, alice.id, "User stories: Early adopter feedback", "twitter", "scheduled", now + timedelta(days=5, hours=9))
    create_series(session, alice.id, "Product Launch Week", "twitter", "pause", [a_tw1.id, a_tw2.id, a_tw3.id, a_tw4.id])

    # Series 2: Instagram Tutorial (weekly, continue on failure)
    a_ig1 = create_post(session, alice.id, "Tutorial Part 1: Getting Started", "instagram", "scheduled", now + timedelta(days=3, hours=10))
    a_ig2 = create_post(session, alice.id, "Tutorial Part 2: Advanced Tips", "instagram", "scheduled", now + timedelta(days=10, hours=10))
    a_ig3 = create_post(session, alice.id, "Tutorial Part 3: Pro Techniques", "instagram", "scheduled", now + timedelta(days=17, hours=10))
    create_series(session, alice.id, "Instagram Tutorial Series", "instagram", "continue", [a_ig1.id, a_ig2.id, a_ig3.id])

    # Standalone posts: spaced 15+ min apart on same platform (constraint-compliant)
    create_post(session, alice.id, "Quick tip: Engagement strategies", "twitter", "scheduled", now + timedelta(days=6, hours=9))
    create_post(session, alice.id, "Quick tip: Hashtag research", "twitter", "scheduled", now + timedelta(days=6, hours=10))  # 60 min later, OK

    # Same time as a Twitter series post but on Instagram — allowed (different platform)
    create_post(session, alice.id, "Behind the scenes: Launch prep", "instagram", "scheduled", now + timedelta(days=2, hours=9))

    # Draft posts (won't appear in series picker)
    create_post(session, alice.id, "Draft: Ideas for Q3 campaign", "twitter", "draft")
    create_post(session, alice.id, "Draft: Collaboration brainstorm", "instagram", "draft")

    # Failed post (won't appear in series picker — must edit to scheduled first)
    create_post(session, alice.id, "Failed: API timeout on upload", "tiktok", "failed", now + timedelta(days=-1, hours=14))

    # Published posts (already done, excluded from picker)
    create_post(session, alice.id, "Welcome to our channel!", "youtube", "published", now + timedelta(days=-5, hours=10))
    create_post(session, alice.id, "Last week's recap", "twitter", "published", now + timedelta(days=-3, hours=9))

    # ── Bob: YouTube series + mixed posts ──

    # Series: YouTube weekly uploads
    b_yt1 = create_post(session, bob.id, "Episode 1: Getting Started with Woodworking", "youtube", "scheduled", now + timedelta(days=1, hours=12))
    b_yt2 = create_post(session, bob.id, "Episode 2: Essential Tools Guide", "youtube", "scheduled", now + timedelta(days=8, hours=12))
    b_yt3 = create_post(session, bob.id, "Episode 3: Your First Project", "youtube", "scheduled", now + timedelta(days=15, hours=12))
    create_series(session, bob.id, "Woodworking for Beginners", "youtube", "continue", [b_yt1.id, b_yt2.id, b_yt3.id])

    # Standalone scheduled posts on various platforms
    create_post(session, bob.id, "Workshop tour timelapse", "tiktok", "scheduled", now + timedelta(days=2, hours=18))
    create_post(session, bob.id, "Tool review: New router table", "youtube", "scheduled", now + timedelta(days=20, hours=12))
    create_post(session, bob.id, "Project showcase: Coffee table", "instagram", "scheduled", now + timedelta(days=4, hours=10))
    create_post(session, bob.id, "LinkedIn article: Why I left tech for woodworking", "linkedin", "scheduled", now + timedelta(days=6, hours=8))

    # Published
    create_post(session, bob.id, "Channel trailer", "youtube", "published", now + timedelta(days=-10, hours=12))
    create_post(session, bob.id, "First Instagram post!", "instagram", "published", now + timedelta(days=-7, hours=15))

    # Draft
    create_post(session, bob.id, "Draft: Sponsorship announcement", "youtube", "draft")

    # ── Charlie: Many Twitter posts (showcases searchable picker) ──

    twitter_topics = [
        "Thread: State of AI in 2026", "Hot take: Remote work debate",
        "Thread: Best dev tools this year", "Quick thought: TypeScript vs Go",
        "Unpopular opinion: Monorepos are overrated", "Thread: How I landed my job",
        "Thread: Building in public update #1", "Thread: Building in public update #2",
        "Thread: Building in public update #3", "Thread: Building in public update #4",
        "Thread: Building in public update #5", "Tip: VSCode shortcuts you need",
        "Tip: Git workflows for solo devs", "Tip: Docker compose for local dev",
        "Announcement: New blog post", "Announcement: Speaking at conference",
        "Thread: Lessons from my first startup", "Thread: Why I switched to Linux",
        "Quick poll: Tabs or spaces?", "Thread: My home office setup 2026",
    ]
    charlie_tw_posts = []
    for i, title in enumerate(twitter_topics):
        # Space posts 30 min apart across several days (15+ min constraint satisfied)
        scheduled = now + timedelta(days=1 + i // 4, hours=9, minutes=(i % 4) * 30)
        p = create_post(session, charlie.id, title, "twitter", "scheduled", scheduled)
        charlie_tw_posts.append(p)

    # Series from first 5 posts
    create_series(session, charlie.id, "Building in Public", "twitter", "pause",
                  [p.id for p in charlie_tw_posts[6:11]])  # the "building in public" updates

    # Series from tips
    create_series(session, charlie.id, "Dev Tips Collection", "twitter", "continue",
                  [p.id for p in charlie_tw_posts[11:14]])  # the tip posts

    # Some LinkedIn posts for variety
    create_post(session, charlie.id, "Career advice: Switching to tech", "linkedin", "scheduled", now + timedelta(days=3, hours=8))
    create_post(session, charlie.id, "My conference talk slides", "linkedin", "scheduled", now + timedelta(days=7, hours=8))

    # Drafts
    create_post(session, charlie.id, "Draft: Year in review thread", "twitter", "draft")
    create_post(session, charlie.id, "Draft: Podcast launch announcement", "twitter", "draft")

    session.close()
    print(f"Seeded data into {DB_PATH}")
    print("Login with: alice@example.com / password123 (or bob@, charlie@)")
    print()
    print("Alice:   2 series (Twitter launch, Instagram tutorial), standalone + draft/failed/published posts")
    print("Bob:     1 series (YouTube woodworking), mixed standalone posts")
    print("Charlie: 2 series (Building in Public, Dev Tips), 20 Twitter posts (tests search picker), LinkedIn posts")


if __name__ == "__main__":
    main()
