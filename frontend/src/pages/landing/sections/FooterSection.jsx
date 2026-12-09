import React from 'react';
import { WordmarkFooter } from '../../../components/ui/wordmark-footer';

const FOOTER_COLUMNS = [
  {
    title: 'Platform',
    links: [
      { label: 'Report an issue', href: '/login' },
      { label: 'How it works', href: '#how-it-works' },
      { label: 'Features', href: '#features' },
    ],
  },
  {
    title: 'Account',
    links: [
      { label: 'Sign in', href: '/login' },
      { label: 'Create account', href: '/signup' },
    ],
  },
  {
    title: 'Resources',
    links: [
      { label: 'Source code (GitHub)', href: 'https://github.com/Shivam760/CivicFix-AI', external: true },
    ],
  },
];

export default function FooterSection() {
  return (
    <WordmarkFooter
      name="CivicFix AI"
      legalName="CivicFix AI"
      year={2026}
      description="Citizens report street issues with GPS-verified photos, officials track repairs, and neighbours within 2 km verify the fix."
      status="All systems normal"
      columns={FOOTER_COLUMNS}
      credit={{
        label: 'Back to top ↑',
        href: '#top',
      }}
    />
  );
}
