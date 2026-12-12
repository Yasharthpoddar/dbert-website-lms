import React from 'react';
import Link from 'next/link';
import { pageMetadata } from '@/lib/seo';
import { lmsInternshipSignupUrl } from '@/lib/lmsLinks';
import Reveal from '@/components/ui/Reveal';
import HandNote from '@/components/ui/HandNote';

export const metadata = pageMetadata('/internships');

export default function InternshipsHubPage() {
  const domains = [
    {
      slug: 'full-stack-development',
      title: 'Full Stack Web Development',
      badge: 'Most Popular',
      desc: 'Build production web apps with React 19, Next.js App Router, TypeScript, and PostgreSQL with pgvector indexing.',
      placement: '100% Guaranteed Production Internship with Dedicated Placement Assistance',
      citySlugs: [
        { slug: 'remote', label: 'Remote' },
        { slug: 'bengaluru', label: 'Bengaluru' },
        { slug: 'delhi-ncr', label: 'Delhi NCR' },
        { slug: 'mumbai', label: 'Mumbai' }
      ]
    },
    {
      slug: 'ai-agent-development',
      title: 'AI Agent & LLM Systems',
      badge: 'Trending #1',
      desc: 'Construct autonomous AI workflow agents with LangGraph, CrewAI tool-calling loops, and local vLLM / Ollama runtimes.',
      placement: '100% Guaranteed Production Internship with Dedicated Placement Assistance',
      citySlugs: [
        { slug: 'remote', label: 'Remote' },
        { slug: 'bengaluru', label: 'Bengaluru' },
        { slug: 'pune', label: 'Pune' },
        { slug: 'hyderabad', label: 'Hyderabad' }
      ]
    },
    {
      slug: 'data-analytics',
      title: 'Data Analytics & Corporate BI',
      badge: 'High Demand',
      desc: 'Engineer SQL query pipelines, programmatically normalise datasets with Pandas, and construct interactive Metabase/Power BI dashboards.',
      placement: '100% Guaranteed Production Internship with Dedicated Placement Assistance',
      citySlugs: [
        { slug: 'remote', label: 'Remote' },
        { slug: 'delhi-ncr', label: 'Delhi NCR' },
        { slug: 'mumbai', label: 'Mumbai' },
        { slug: 'bengaluru', label: 'Bengaluru' }
      ]
    },
    {
      slug: 'python-automation',
      title: 'Python Automation & Scraping',
      badge: 'Fast-Track',
      desc: 'Write concurrent Playwright scrapers, configure Celery/Redis task workers, and automate high-throughput data extraction.',
      placement: '100% Guaranteed Production Internship with Dedicated Placement Assistance',
      citySlugs: [
        { slug: 'remote', label: 'Remote' },
        { slug: 'pune', label: 'Pune' },
        { slug: 'hyderabad', label: 'Hyderabad' },
        { slug: 'chennai', label: 'Chennai' }
      ]
    },
    {
      slug: 'devops-cloud',
      title: 'DevOps & Cloud Engineering',
      badge: 'Infrastructure',
      desc: 'Deploy Docker microservices, configure Kubernetes clusters, build automated GitHub Actions CI/CD pipelines, and manage AWS EC2/VPC.',
      placement: '100% Guaranteed Production Internship with Dedicated Placement Assistance',
      citySlugs: [
        { slug: 'remote', label: 'Remote' },
        { slug: 'bengaluru', label: 'Bengaluru' },
        { slug: 'noida', label: 'Noida' },
        { slug: 'hyderabad', label: 'Hyderabad' }
      ]
    },
    {
      slug: 'ui-ux-design',
      title: 'UI/UX Design & Prototyping',
      badge: 'Design Track',
      desc: 'Design component libraries, auto-layout tokens, UX research journeys, and interactive high-fidelity prototypes in Figma.',
      placement: '100% Guaranteed Production Internship with Dedicated Placement Assistance',
      citySlugs: [
        { slug: 'remote', label: 'Remote' },
        { slug: 'mumbai', label: 'Mumbai' },
        { slug: 'delhi-ncr', label: 'Delhi NCR' },
        { slug: 'bengaluru', label: 'Bengaluru' }
      ]
    },
    {
      slug: 'cybersecurity',
      title: 'Cybersecurity & Threat Defense',
      badge: 'High Security',
      desc: 'Audit web endpoints for OWASP Top 10 vulnerabilities, conduct network pen-testing with Burp Suite, and implement SOC log pipelines.',
      placement: '100% Guaranteed Production Internship with Dedicated Placement Assistance',
      citySlugs: [
        { slug: 'remote', label: 'Remote' },
        { slug: 'bengaluru', label: 'Bengaluru' },
        { slug: 'hyderabad', label: 'Hyderabad' },
        { slug: 'pune', label: 'Pune' }
      ]
    },
    {
      slug: 'mobile-app-development',
      title: 'Mobile App Development (Flutter)',
      badge: 'Cross-Platform',
      desc: 'Develop native-grade cross-platform apps with Flutter, Dart, Riverpod state management, and SQLite offline synchronization.',
      placement: '100% Guaranteed Production Internship with Dedicated Placement Assistance',
      citySlugs: [
        { slug: 'remote', label: 'Remote' },
        { slug: 'delhi-ncr', label: 'Delhi NCR' },
        { slug: 'chennai', label: 'Chennai' },
        { slug: 'bengaluru', label: 'Bengaluru' }
      ]
    },
    {
      slug: 'generative-ai',
      title: 'Generative AI & LLM Systems',
      badge: 'Deep Tech',
      desc: 'Fine-tune open-weights LLMs with LoRA/QLoRA, construct dense vector search with Reciprocal Rank Fusion, and deploy vLLM.',
      placement: '100% Guaranteed Production Internship with Dedicated Placement Assistance',
      citySlugs: [
        { slug: 'remote', label: 'Remote' },
        { slug: 'bengaluru', label: 'Bengaluru' },
        { slug: 'hyderabad', label: 'Hyderabad' },
        { slug: 'mumbai', label: 'Mumbai' }
      ]
    },
    {
      slug: 'digital-marketing',
      title: 'Digital Marketing & Growth',
      badge: 'Growth Track',
      desc: 'Execute technical SEO, schema optimization, GA4 funnel attribution, and high-intent conversion optimization across products.',
      placement: '100% Guaranteed Production Internship with Dedicated Placement Assistance',
      citySlugs: [
        { slug: 'remote', label: 'Remote' },
        { slug: 'bengaluru', label: 'Bengaluru' },
        { slug: 'pune', label: 'Pune' },
        { slug: 'delhi-ncr', label: 'Delhi NCR' }
      ]
    }
  ];

  const jsonLd = {
    '@context': 'https://schema.org',
    '@type': 'ItemList',
    name: 'DBERT Remote Internships Across India',
    itemListElement: domains.map((d, idx) => ({
      '@type': 'ListItem',
      position: idx + 1,
      name: `${d.title} Remote Internship`,
      url: `https://dbert.in/internships/${d.slug}/remote`
    }))
  };

  return (
    <div className="glow-wrapper">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />
      <div className="glow-spot"></div>

      {/* Hero Header */}
      <div className="container page-head">
        <div className="doclabel">
          Remote internship discovery
        </div>
        <div className="stack-h justify-center align-baseline gap-3 flex-wrap">
          <h1 className="page-title">
            Remote Internships Across India
          </h1>
          <HandNote tone="amber">
            live client repos · 100% Guaranteed Production Internship with Dedicated Placement Assistance ✎
          </HandNote>
        </div>
        <p className="lede-wide">
          Explore internship opportunities and startup engineering sprints. Build production software under senior review, secure 100% Guaranteed Production Internship with Dedicated Placement Assistance, and graduate with cryptographic MSME credentials.
        </p>

        <div className="flex justify-center gap-3 flex-wrap mt-4">
          <span className="proof-mark proof-mark-signal">
            <span>Current listings on the LMS</span>
          </span>
          <span className="proof-mark">
            <span>100% Guaranteed Production Internship with Dedicated Placement Assistance</span>
          </span>
          <span className="proof-mark">
            <span>✓ Turnitin Originality Rubrics</span>
          </span>
          <span className="proof-mark">
            <span>✓ Verified MSME Entity</span>
          </span>
        </div>
      </div>

      {/* Quick Launchpad to LMS */}
      <div className="section-band">
        <div className="container center">
          <div className="doclabel mb-2">§ 02 — LIVE SPRINT GATEWAY</div>
          <h2 className="section-title mb-2">Find current internship openings</h2>
          <p className="band-lede mb-6">
            Browse current openings and follow your application on the LMS.
          </p>
          <div className="flex justify-center gap-4 flex-wrap">
            <a
              href="https://lms.dbert.in/internships"
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-primary btn-lg"
            >
              Browse internships on the LMS ↗
            </a>
            <a
              href="https://lms.dbert.in/#signup"
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-outline btn-lg"
            >
              Start a cohort application ↗
            </a>
          </div>
        </div>
      </div>

      {/* Domain Tracks Grid */}
      <div className="container pad-block">
        <div className="doclabel mb-2">§ 03 — SPECIALIZED TECHNICAL DOMAINS</div>
        <h2 className="section-title">
          Explore Internships by Domain
        </h2>
        <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3 my-6">
          {domains.map((domain) => (
            <Reveal key={domain.slug} as="div">
              <div className="card p-6 bg-card border border-line flex flex-col justify-between h-full group hover:border-accent transition-colors">
                <div>
                  <div className="flex justify-between items-center mb-3">
                    <span className="tag-chip text-xs font-mono">{domain.badge}</span>
                    <span className="text-xs font-mono text-emerald-400 font-semibold">{domain.placement}</span>
                  </div>
                  <h3 className="font-mono text-xl font-bold text-white group-hover:text-accent transition-colors mb-2">
                    {domain.title}
                  </h3>
                  <p className="text-xs leading-relaxed mb-4 text-[var(--text-secondary)]">
                    {domain.desc}
                  </p>
                </div>
                <div className="pt-4 border-t border-line/50 mt-auto">
                  <div className="flex flex-wrap gap-1.5 mb-3" aria-label={`${domain.title} city hubs`}>
                    {domain.citySlugs.map((c) => (
                      <Link
                        key={c.slug}
                        href={`/internships/${domain.slug}/${c.slug}`}
                        className="tag-chip text-[11px] font-mono hover:border-accent hover:text-accent transition-colors"
                      >
                        📍 {c.label}
                      </Link>
                    ))}
                    <Link
                      href={`/internships/${domain.slug}`}
                      className="text-[11px] font-mono text-accent hover:underline px-1.5 py-0.5"
                    >
                      All 18 Cities &rarr;
                    </Link>
                  </div>
                  <div className="flex flex-col gap-2">
                    <Link
                      href={`/enroll/1999?domain=${encodeURIComponent(domain.title)}`}
                      className="btn btn-primary btn-sm text-center"
                    >
                      Fast-Track Seat (₹1,999 Program) &rarr;
                    </Link>
                    <a
                      href={lmsInternshipSignupUrl(domain.slug)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn btn-outline btn-sm text-center"
                    >
                      Apply on LMS (₹499 Track) ↗
                    </a>
                    <a
                      href={`https://lms.dbert.in/internships/${domain.slug}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn btn-outline btn-sm text-center"
                    >
                      View Live Postings on Portal ↗
                    </a>
                    <Link
                      href={`/learners/courses/${domain.slug}`}
                      className="text-[11px] font-mono text-center text-muted hover:text-accent transition-colors pt-1"
                    >
                      Inspect 8-Week Course Syllabus &rarr;
                    </Link>
                  </div>
                </div>
              </div>
            </Reveal>
          ))}
        </div>
      </div>

      {/* Acceleration Callout */}
      <div className="band-top">
        <div className="container">
          <div className="doclabel mb-2">§ 04 — INCUBATION FELLOWSHIP &amp; SEAT CONFIRMATION</div>
          <div className="bento-card cta-panel text-center">
            <h2 className="card-title">Join the Applied AI Fellowship</h2>
            <p className="page-lede max-w-2xl mx-auto mb-6">
              Skip traditional queues and join an embedded venture sprint building live production systems for incubated startups. 2-month sprints, senior pull request code reviews, and guaranteed MSME credential issuance.
            </p>
            <div className="flex justify-center gap-3 flex-wrap">
              <Link href="/enroll/1999" className="btn btn-primary btn-lg">
                Confirm Fellowship Seat (₹1,999 Program) →
              </Link>
              <Link href="/learners/fellowship" className="btn btn-outline btn-lg">
                Inspect Fellowship Curriculum →
              </Link>
              <Link href="/startups/portfolio/dhanvee" className="btn btn-outline btn-lg">
                Explore Dhanvee Fintech Roles →
              </Link>
            </div>
            <div className="mt-6 pt-5 border-t border-line/50 flex justify-center gap-4 flex-wrap text-xs">
              <Link href="/blog/inside-dbert-engineering-sprints-rag-saas-security-qa-ocr-bots" className="text-accent hover:underline">
                Inside DBERT Sprints (RAG, SaaS, OWASP, QA, OCR, Bots) →
              </Link>
              <Link href="/blog/dbert-unpaid-internship-vs-paid-corporate-vs-self-learning" className="text-accent hover:underline">
                Unpaid vs. Paid vs. Self-Learning Comparison →
              </Link>
              <Link href="/blog/dbert-1999-program-non-refundable-value-breakdown" className="text-accent hover:underline">
                ₹1,999 Fee &amp; Deliverables Breakdown →
              </Link>
              <Link href="/blog/how-to-verify-dbert-internship-and-get-hired" className="text-accent hover:underline">
                How to Verify &amp; Get Hired →
              </Link>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
