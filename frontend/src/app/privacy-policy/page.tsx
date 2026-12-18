"use client";

import React from "react";
import Link from "next/link";
import { ArrowLeft, ShieldCheck } from "lucide-react";

export default function PrivacyPolicyPage() {
  return (
    <div className="min-h-screen bg-slate-50 dark:bg-black text-slate-900 dark:text-zinc-100 py-10 px-4 sm:px-6 lg:px-8">
      <div className="max-w-4xl mx-auto">
        <div className="mb-6">
          <Link
            href="/settings"
            className="inline-flex items-center gap-2 text-sm font-semibold text-slate-600 dark:text-zinc-400 hover:text-brand-indigo dark:hover:text-indigo-400 transition"
          >
            <ArrowLeft className="w-4 h-4" />
            Back to Settings
          </Link>
        </div>

        <article className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-950 p-6 sm:p-10 shadow-saas-lg space-y-8">
          <header className="border-b border-slate-200 dark:border-zinc-800 pb-6">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-50 dark:bg-indigo-950/60 text-brand-indigo dark:text-indigo-300 text-xs font-semibold mb-4">
              <ShieldCheck className="w-3.5 h-3.5" />
              Job360 Legal
            </div>
            <h1 className="text-3xl font-extrabold tracking-tight text-slate-900 dark:text-zinc-100">
              PRIVACY POLICY
            </h1>
            <p className="text-sm text-slate-500 dark:text-zinc-400 mt-2">
              Last updated December 18, 2026
            </p>
          </header>

          <section className="space-y-4 text-sm leading-relaxed text-slate-700 dark:text-zinc-300">
            <p>
              This Privacy Notice for <strong>Job360</strong> (&ldquo;we,&rdquo;
              &ldquo;us,&rdquo; or &ldquo;our&rdquo;), describes how and why we
              might access, collect, store, use, and/or share
              (&ldquo;process&rdquo;) your personal information when you use our
              services (&ldquo;Services&rdquo;), including when you:
            </p>
            <ul className="list-disc pl-6 space-y-1.5">
              <li>
                Visit our website or any Job360 web application that links to
                this Privacy Notice.
              </li>
              <li>
                Use Job360&rsquo;s AI Career Workspace, including Explore Jobs,
                Resume Studio, 2-Panel Customizer, AI Career Copilot, Mock
                Interview Studio, Skill Assessments, Application Tracker, and
                Referral &amp; Outreach tools.
              </li>
              <li>
                Use Job360 as an employer or recruiter to post jobs, review
                candidates, and manage recruiting workflows. Job360 provides
                software and AI tools only; it is not an employer, staffing
                agency, or a party to any employment contracts.
              </li>
              <li>
                Engage with us in other related ways, including customer support,
                marketing, or events.
              </li>
            </ul>
            <p>
              <strong>Questions or concerns?</strong> Reading this Privacy
              Notice will help you understand your privacy rights and choices.
              If you do not agree with our policies and practices, please do not
              use our Services. If you still have any questions or concerns,
              please contact us at{" "}
              <a
                href="mailto:legal@job360.ai"
                className="text-brand-indigo dark:text-indigo-400 underline"
              >
                legal@job360.ai
              </a>
              .
            </p>
          </section>

          <section className="space-y-3 text-sm leading-relaxed text-slate-700 dark:text-zinc-300">
            <h2 className="text-lg font-bold text-slate-900 dark:text-zinc-100">
              SUMMARY OF KEY POINTS
            </h2>
            <ul className="list-disc pl-6 space-y-2">
              <li>
                <strong>What personal information do we process?</strong> When
                you visit, use, or navigate our Services, we process personal
                information depending on how you interact with Job360, the
                choices you make, and the features you use (such as your
                account email, resumes, job preferences, and interview
                practice).
              </li>
              <li>
                <strong>Do we process any sensitive personal information?</strong>{" "}
                We only process sensitive information (such as optional
                demographic/EEO details) when necessary with your explicit
                consent or as permitted by applicable law.
              </li>
              <li>
                <strong>How do we process your information?</strong> We process
                your information to provide, improve, and administer our
                Services, personalize job matching and resume tailoring,
                communicate with you, prevent fraud, and comply with law.
              </li>
              <li>
                <strong>How do we keep your information safe?</strong> We use
                appropriate technical and organizational security measures,
                including encrypted storage and secure authentication, to
                protect your data.
              </li>
              <li>
                <strong>What are your rights?</strong> Depending on where you
                live, you may have rights to access, correct, export, or delete
                your personal information. You can delete your account anytime
                in{" "}
                <Link
                  href="/settings"
                  className="text-brand-indigo dark:text-indigo-400 underline"
                >
                  Settings &rarr; Login &amp; Security
                </Link>
                .
              </li>
            </ul>
          </section>

          <section className="space-y-3 text-sm leading-relaxed text-slate-700 dark:text-zinc-300">
            <h2 className="text-lg font-bold text-slate-900 dark:text-zinc-100">
              1. WHAT INFORMATION DO WE COLLECT?
            </h2>
            <p>
              <strong>Personal information you disclose to us:</strong> We
              collect personal information that you voluntarily provide when you
              register on Job360, build or upload a resume, practice mock
              interviews, track applications, or contact us. This may include:
            </p>
            <ul className="list-disc pl-6 space-y-1">
              <li>Names, email addresses, passwords, and account preferences</li>
              <li>
                Professional information: resumes, cover letters, portfolios,
                LinkedIn/profile links, employment history, education, skills,
                certifications, and ATS match scores
              </li>
              <li>
                AI workspace inputs: job descriptions, tailored resume edits,
                AI Career Copilot chat messages, and Mock Interview responses
              </li>
              <li>
                Payment &amp; credits data: handled securely by our payment
                processor (e.g., Stripe); Job360 does not store full card numbers
              </li>
              <li>
                Employer account &amp; recruiting data: company details, job
                postings, and candidate evaluation notes used solely for bona
                fide recruiting
              </li>
            </ul>
            <p>
              <strong>Information automatically collected:</strong> We
              automatically collect certain technical data when you visit or use
              Job360, such as your IP address, browser and device
              characteristics, operating system, language preferences, referring
              URLs, and usage/diagnostic logs to maintain security and improve
              stability.
            </p>
          </section>

          <section className="space-y-3 text-sm leading-relaxed text-slate-700 dark:text-zinc-300">
            <h2 className="text-lg font-bold text-slate-900 dark:text-zinc-100">
              2. HOW DO WE PROCESS YOUR INFORMATION?
            </h2>
            <ul className="list-disc pl-6 space-y-1">
              <li>
                Facilitate account creation, authentication, and account
                management
              </li>
              <li>
                Deliver AI-powered job matching, resume tailoring, mock
                interviews, skill assessments, and career coaching
              </li>
              <li>
                Manage AI Credits, billing, and subscription or credit
                transactions
              </li>
              <li>
                Protect our Services against fraud, abuse, and unauthorized
                access
              </li>
              <li>
                Respond to user inquiries, provide support, and improve platform
                performance
              </li>
            </ul>
          </section>

          <section className="space-y-3 text-sm leading-relaxed text-slate-700 dark:text-zinc-300">
            <h2 className="text-lg font-bold text-slate-900 dark:text-zinc-100">
              3. WHEN AND WITH WHOM DO WE SHARE YOUR PERSONAL INFORMATION?
            </h2>
            <p>
              We do not sell your personal information. We may share your
              information only with:
            </p>
            <ul className="list-disc pl-6 space-y-1">
              <li>
                <strong>Cloud, Hosting &amp; Infrastructure Providers:</strong>{" "}
                To host Job360 and store your workspace data securely
              </li>
              <li>
                <strong>AI/ML Processing Providers:</strong> To power resume
                tailoring, mock interviews, and career copilot features under
                strict data-processing agreements
              </li>
              <li>
                <strong>Payment Processors:</strong> To process credit or plan
                purchases securely
              </li>
              <li>
                <strong>Employers &amp; Recruiters:</strong> Only when you
                apply, enable profile visibility, or share your application
                materials
              </li>
              <li>
                <strong>Legal &amp; Business Transfers:</strong> When required
                by law or in connection with a merger, acquisition, or asset
                transfer
              </li>
            </ul>
          </section>

          <section className="space-y-3 text-sm leading-relaxed text-slate-700 dark:text-zinc-300">
            <h2 className="text-lg font-bold text-slate-900 dark:text-zinc-100">
              4. ARTIFICIAL INTELLIGENCE-BASED PRODUCTS
            </h2>
            <p>
              Job360 offers AI-powered features (Resume Studio, 2-Panel
              Customizer, AI Career Copilot, Mock Interview Studio, and
              AI-assisted job matching). Your inputs and outputs are processed
              by our AI service providers solely to deliver these features to
              you in accordance with this Privacy Notice. AI assessments do not
              make automated hiring decisions.
            </p>
          </section>

          <section className="space-y-3 text-sm leading-relaxed text-slate-700 dark:text-zinc-300">
            <h2 className="text-lg font-bold text-slate-900 dark:text-zinc-100">
              5. COOKIES, THEME PREFERENCES &amp; TRACKING
            </h2>
            <p>
              We use essential cookies and local storage (such as saving your
              authentication session and Light/Black theme preference) to keep
              Job360 working smoothly. You can manage cookies through your
              browser settings.
            </p>
          </section>

          <section className="space-y-3 text-sm leading-relaxed text-slate-700 dark:text-zinc-300">
            <h2 className="text-lg font-bold text-slate-900 dark:text-zinc-100">
              6. DATA RETENTION, SECURITY &amp; MINORS
            </h2>
            <p>
              We keep your personal information only as long as necessary to
              provide our Services or as required by law. We implement
              appropriate technical and organizational safeguards to protect
              your data, though no internet transmission is 100% secure. Job360
              is not intended for individuals under 18 years of age.
            </p>
          </section>

          <section className="space-y-3 text-sm leading-relaxed text-slate-700 dark:text-zinc-300">
            <h2 className="text-lg font-bold text-slate-900 dark:text-zinc-100">
              7. YOUR PRIVACY RIGHTS &amp; ACCOUNT DELETION
            </h2>
            <p>
              Depending on your location (including the EEA, UK, Switzerland,
              Canada, and US states), you have the right to access, correct,
              export, or delete your personal data, or withdraw consent. You can
              permanently delete your Job360 account and all associated data at
              any time from{" "}
              <Link
                href="/settings"
                className="text-brand-indigo dark:text-indigo-400 underline"
              >
                Settings &rarr; Login &amp; Security &rarr; Delete my account
              </Link>
              , or by emailing{" "}
              <a
                href="mailto:legal@job360.ai"
                className="text-brand-indigo dark:text-indigo-400 underline"
              >
                legal@job360.ai
              </a>
              .
            </p>
          </section>

          <section className="space-y-2 text-sm leading-relaxed text-slate-700 dark:text-zinc-300 border-t border-slate-200 dark:border-zinc-800 pt-6">
            <h2 className="text-lg font-bold text-slate-900 dark:text-zinc-100">
              8. CONTACT US
            </h2>
            <p>
              If you have questions or comments about this Privacy Notice,
              please contact us at{" "}
              <a
                href="mailto:legal@job360.ai"
                className="text-brand-indigo dark:text-indigo-400 underline"
              >
                legal@job360.ai
              </a>
              .
            </p>
          </section>
        </article>
      </div>
    </div>
  );
}
