/**
 * src/constants/civicCategories.js
 *
 * Issue categories, matching ISSUE_CATEGORIES in backend/app/models/choices.py
 * (database-schema.md section 2 is the source of truth).
 * A report's category may also be null ("not set yet").
 */

export const CIVIC_CATEGORIES = [
  {
    id: 'road_damage',
    label: 'Road damage',
    description: 'Potholes, broken road surface, damaged footpaths',
  },
  {
    id: 'garbage',
    label: 'Garbage',
    description: 'Overflowing bins, uncollected waste, illegal dumping',
  },
  {
    id: 'streetlight',
    label: 'Streetlight',
    description: 'Lights that are off, flickering, or damaged',
  },
  {
    id: 'other',
    label: 'Other',
    description: 'Any other civic problem',
  },
  {
    id: 'classroom_infrastructure',
    label: 'Classroom infrastructure',
    description: 'Desks, projectors, AC, doors, or lecture hall maintenance',
  },
  {
    id: 'hostel_facilities',
    label: 'Hostel facilities',
    description: 'Hostel rooms, plumbing, electrical, or mess maintenance',
  },
  {
    id: 'drinking_water',
    label: 'Drinking water',
    description: 'Water coolers, RO purifiers, or drinking water supply',
  },
  {
    id: 'washroom_sanitation',
    label: 'Washroom / sanitation',
    description: 'Restroom cleanliness, drainage, or water supply',
  },
  {
    id: 'campus_lighting',
    label: 'Campus lighting',
    description: 'Campus walkways, parking, or academic block lights',
  },
  {
    id: 'campus_roads',
    label: 'Campus roads',
    description: 'Internal campus roads, speed bumps, or walkways',
  },
  {
    id: 'waste_management',
    label: 'Waste management',
    description: 'Campus dustbins, recycling, or waste collection',
  },
  {
    id: 'other_campus_issues',
    label: 'Other campus issues',
    description: 'Any other university campus maintenance issue',
  },
];

export const CATEGORY_MAP = CIVIC_CATEGORIES.reduce((acc, cat) => {
  acc[cat.id] = cat;
  return acc;
}, {});

export function categoryLabel(category) {
  if (!category) return 'Category not set';
  return CATEGORY_MAP[category]?.label || category;
}
