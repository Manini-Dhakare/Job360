export interface JobSubgroup {
  title: string;
  roles: string[];
}

export interface JobCategoryGroup {
  category: string;
  subgroups: JobSubgroup[];
}

export const JOB_FUNCTION_GROUPS: JobCategoryGroup[] = [
  {
    category: "Software/Internet/AI",
    subgroups: [
      {
        title: "Software Engineering",
        roles: [
          "Software Engineer",
          "Full-Stack Engineer",
          "Frontend Engineer",
          "Backend Engineer",
          "AI / ML Engineer",
          "DevOps / Cloud Engineer",
          "QA / SDET Engineer",
          "Mobile Engineer (iOS/Android)",
          "Systems / Embedded Engineer",
        ],
      },
      {
        title: "Data & Artificial Intelligence",
        roles: [
          "Data Scientist",
          "Data Analyst",
          "Data Engineer",
          "Machine Learning Engineer",
          "MLOps Engineer",
          "Computer Vision Engineer",
          "NLP / GenAI Specialist",
        ],
      },
      {
        title: "Cloud & Infrastructure",
        roles: [
          "Cloud Architect",
          "Site Reliability Engineer (SRE)",
          "Cyber Security Engineer",
          "Database Administrator",
          "Network Engineer",
        ],
      },
    ],
  },
  {
    category: "Consulting",
    subgroups: [
      {
        title: "IT Consulting",
        roles: [
          "Business Analyst",
          "Data Consultant",
          "IT Consultant",
          "Cyber Security Consultant",
        ],
      },
      {
        title: "Business Strategy & Management Consulting",
        roles: [
          "Business Strategy Consultant",
          "Market Research Analyst",
          "Operations Consultant",
          "Change Management Consultant",
        ],
      },
      {
        title: "Financial Advisory",
        roles: [
          "Financial Consultant",
          "Risk Management Consultant",
          "Mergers & Acquisitions (M&A) Consultant",
        ],
      },
    ],
  },
  {
    category: "Product",
    subgroups: [
      {
        title: "Product Management",
        roles: [
          "Product Manager",
          "Product Analyst",
          "Technical Product Manager",
          "AI Product Manager",
          "Associate Product Manager (APM)",
          "Growth Product Manager",
        ],
      },
    ],
  },
  {
    category: "Marketing",
    subgroups: [
      {
        title: "Digital & Growth Marketing",
        roles: [
          "Digital Marketing Specialist",
          "SEO Specialist",
          "Content Strategist",
          "Social Media Manager",
          "Performance Marketing Specialist",
        ],
      },
      {
        title: "Brand & Communications",
        roles: [
          "Brand Manager",
          "Public Relations Specialist",
          "Copywriter",
          "Marketing Analyst",
        ],
      },
    ],
  },
  {
    category: "Finance",
    subgroups: [
      {
        title: "Corporate Finance & Banking",
        roles: [
          "Financial Analyst",
          "Investment Banking Analyst",
          "Treasury Analyst",
          "Corporate Controller",
          "Portfolio Manager",
        ],
      },
    ],
  },
  {
    category: "Sales",
    subgroups: [
      {
        title: "Sales & Business Development",
        roles: [
          "Business Development Representative (BDR)",
          "Sales Development Representative (SDR)",
          "Account Executive",
          "Enterprise Account Executive",
          "Sales Manager",
        ],
      },
      {
        title: "Client & Account Management",
        roles: [
          "Account Manager",
          "Customer Success Manager",
          "Client Relationship Manager",
        ],
      },
    ],
  },
  {
    category: "Production/Manufacturing",
    subgroups: [
      {
        title: "Manufacturing & Industrial Engineering",
        roles: [
          "Manufacturing Engineer",
          "Process Engineer",
          "Quality Assurance Specialist",
          "Plant Operations Manager",
          "Industrial Engineer",
        ],
      },
    ],
  },
  {
    category: "Customer Service",
    subgroups: [
      {
        title: "Customer Support & Experience",
        roles: [
          "Customer Support Specialist",
          "Technical Support Engineer",
          "Help Desk Specialist",
          "Client Experience Associate",
        ],
      },
    ],
  },
  {
    category: "Creative & Design",
    subgroups: [
      {
        title: "Product & Graphic Design",
        roles: [
          "UI/UX Designer",
          "Product Designer",
          "Graphic Designer",
          "Visual Designer",
          "Motion Graphics Artist",
        ],
      },
    ],
  },
  {
    category: "Logistics/Supply Chain",
    subgroups: [
      {
        title: "Supply Chain & Operations",
        roles: [
          "Supply Chain Analyst",
          "Logistics Coordinator",
          "Procurement Specialist",
          "Operations Manager",
          "Inventory Planner",
        ],
      },
    ],
  },
  {
    category: "Public Sector and Government",
    subgroups: [
      {
        title: "Government & Public Policy",
        roles: [
          "Public Policy Analyst",
          "Government Affairs Specialist",
          "Program Manager",
          "Grants Coordinator",
        ],
      },
    ],
  },
  {
    category: "Legal Services",
    subgroups: [
      {
        title: "Legal & Compliance",
        roles: [
          "Corporate Counsel",
          "Compliance Officer",
          "Legal Analyst",
          "Paralegal",
          "Contract Manager",
        ],
      },
    ],
  },
  {
    category: "Education and Training",
    subgroups: [
      {
        title: "Education & Instructional Design",
        roles: [
          "Instructional Designer",
          "Technical Trainer",
          "Curriculum Developer",
          "Academic Advisor",
        ],
      },
    ],
  },
  {
    category: "Accounting",
    subgroups: [
      {
        title: "Accounting & Audit",
        roles: [
          "Staff Accountant",
          "Senior Accountant",
          "Internal Auditor",
          "Tax Consultant",
          "Certified Public Accountant (CPA)",
        ],
      },
    ],
  },
  {
    category: "Real Estate/Architecture",
    subgroups: [
      {
        title: "Real Estate & Architecture",
        roles: [
          "Real Estate Analyst",
          "Property Manager",
          "Architectural Designer",
          "Urban Planner",
        ],
      },
    ],
  },
  {
    category: "Energy/Environmental",
    subgroups: [
      {
        title: "Sustainability & Clean Energy",
        roles: [
          "Environmental Consultant",
          "Sustainability Analyst",
          "Renewable Energy Engineer",
          "Energy Analyst",
        ],
      },
    ],
  },
];
