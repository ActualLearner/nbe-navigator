/**
 * The subjects people come with, each with the documents to read first.
 *
 * `what` was checked against the document's own text (2026-12-22). `id` is the
 * document's address, /documents/<id>. A `question` shows only once the chat can
 * search its document. Plain data without imports: the sitemap script reads it too.
 */
export const topics = [
  {
    slug: 'forex-and-trade',
    name: 'Forex and trade',
    intro: 'Paying for imports, keeping export earnings, and carrying money across the border.',
    documents: [
      {
        id: 98,
        name: 'Foreign exchange directive',
        what: 'The main rulebook: imports, exports, foreign currency accounts, foreign loans and cash at the border.',
        question: 'How much birr can I carry when I travel out of Ethiopia?',
      },
      {
        id: 23,
        name: 'Foreign exchange directive, February 2026 amendment',
        what: 'Among other changes, service exporters may keep all their export earnings in a foreign currency account.',
        question: 'How much of my export earnings can I keep in foreign currency?',
      },
      {
        id: 68,
        name: 'Foreign exchange directive, May 2026 amendment',
        what: 'Banks approve more import payment terms themselves, without asking the National Bank first.',
      },
      {
        id: 70,
        name: 'Imports on a franco valuta basis',
        what: 'Bringing goods in without buying foreign currency from an Ethiopian bank, and who may do so.',
        question: 'Who can import goods on a franco valuta basis?',
      },
    ],
    library: '/documents?q=foreign+exchange',
    includes: doc => doc.source_slug === 'nbe' && /\bF[XV]D\b|foreign (exchange|currency)|franco valuta/i.test(doc.title),
  },
  {
    slug: 'tax',
    name: 'Tax',
    intro: 'Income tax, VAT and excise, and how to deal with the tax authority.',
    documents: [
      {
        id: 346,
        name: 'Federal Income Tax Proclamation, No. 979/2016',
        what: 'The income tax law. Read it with the 2025 amendment, which changed the rates.',
      },
      {
        id: 342,
        name: 'Income tax amendment, No. 1395/2025',
        what: 'New tax rates for salaries, and Birr 2,000,000 in yearly turnover as the line between taxpayer categories.',
        question: 'What are the income tax rates on a monthly salary?',
      },
      {
        id: 347,
        name: 'Value Added Tax Proclamation, No. 1341/2024',
        what: 'Who must register for VAT (from Birr 2,000,000 in taxable sales) and how VAT is charged.',
        question: 'When does a business have to register for VAT?',
      },
      {
        id: 356,
        name: 'Excise Tax Proclamation, No. 1186/2020',
        what: 'Which goods and services carry excise tax, and at what rate.',
      },
      {
        id: 336,
        name: 'Tax Administration Proclamation, No. 983/2016',
        what: 'Dealing with the tax authority: decisions, objections and penalties. Amended in 2026 by No. 1434.',
        question: 'How do I object to a tax decision?',
      },
    ],
    library: '/documents?source=mor',
    includes: doc => doc.source_slug === 'mor' && /proclamation|regulation|directive/i.test(doc.category),
  },
  {
    slug: 'banking-and-credit',
    name: 'Banking and credit',
    intro: 'Loans, interest, collateral, and the rules banks and lenders work under.',
    documents: [
      {
        id: 24,
        name: 'Interest rates',
        what: 'Each bank sets its own deposit and lending rates.',
        question: 'Who decides the interest rate on a bank loan?',
      },
      {
        id: 168,
        name: 'Financial consumer protection',
        what: 'What a bank or lender must tell you, which contract terms are unfair, and how to complain.',
        question: 'How do I complain about my bank?',
      },
      {
        id: 204,
        name: 'Valuing movable collateral',
        what: 'How livestock, patents and other movable property are valued and registered as security for a loan.',
        question: 'Can I use livestock or equipment as collateral for a loan?',
      },
      {
        id: 135,
        name: 'Microfinance licence',
        what: 'What it takes to open a microfinance institution and to renew its licence.',
        question: 'What do I need to open a microfinance institution?',
      },
      {
        id: 2,
        name: 'Banking Business Proclamation, No. 1360/2025',
        what: 'The law on banks: what they may do, how they are licensed, and what happens when one fails.',
      },
    ],
    library: '/documents?category=Directives',
    includes: doc => doc.source_slug === 'nbe'
      && /\b(SBB|MFI|CGFB|MCR|INT)\b|\bbank(s|ing)?\b(?!.*\bagent)|microfinance|collateral/i.test(doc.title)
      && /directive|proclamation/i.test(doc.category),
  },
  {
    slug: 'payments-and-mobile-money',
    name: 'Payments and mobile money',
    intro: 'Mobile money, agents, cash limits, and licences for payment companies.',
    documents: [
      {
        id: 212,
        name: 'Cash withdrawal limit',
        what: 'How much cash a person or a company may take out in a day and in a month.',
        question: 'How much cash can a company withdraw from the bank in a day?',
      },
      {
        id: 110,
        name: 'Payment instrument issuers',
        what: 'The licence to issue electronic money, such as a mobile wallet.',
        question: 'What do I need for a licence to issue mobile money?',
      },
      {
        id: 207,
        name: 'Payment system operators',
        what: 'The licence to run a payment system that others use, such as a switch or a payment gateway.',
      },
      {
        id: 219,
        name: 'Guide to the payment system operator licence',
        what: 'The five phases of an application, from first contact to launch.',
        question: 'What are the steps to get a payment system operator licence?',
      },
      {
        id: 215,
        name: 'Use of agents',
        what: 'Serving customers through shops and other agents: who may do it and under which conditions.',
      },
    ],
    library: '/documents?q=payment',
    includes: doc => doc.source_slug === 'nbe' && /\b(ONPS|FIS)\b|payment|digital|sandbox/i.test(doc.title),
  },
  {
    slug: 'capital-markets',
    name: 'Capital markets',
    intro: 'Selling shares, investing, and trading on the Ethiopian Securities Exchange.',
    documents: [
      {
        id: 661,
        name: 'Capital Market Proclamation, No. 1248/2021',
        what: 'The law that set up the capital market and the authority that supervises it.',
      },
      {
        id: 653,
        name: 'Offering shares to the public',
        what: 'When you need a prospectus, what goes in it, and which small offers are exempt.',
        question: 'When does a company need a prospectus to sell shares?',
      },
      {
        id: 328,
        name: 'Exchange fees',
        what: 'What membership, listing and trading cost on the Ethiopian Securities Exchange.',
        question: 'What does it cost to list shares on the Ethiopian Securities Exchange?',
      },
      {
        id: 331,
        name: 'Over-the-counter market rules',
        what: 'Trading securities that are not listed on the exchange.',
        question: 'How does trading on the over-the-counter market work?',
      },
      {
        id: 668,
        name: 'Licences for brokers and advisers',
        what: 'Which services need a licence, how to get one, and how much capital it takes.',
      },
    ],
    library: '/documents?source=ecma',
    includes: doc => ['ecma', 'esx'].includes(doc.source_slug) && !/draft/i.test(doc.category),
  },
]
