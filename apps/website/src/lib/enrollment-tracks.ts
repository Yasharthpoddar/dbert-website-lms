// The LMS accepts these nine enrollment tracks. Catalogue specializations map to their parent track.
export const ENROLLMENT_TRACKS = [
  'AI Agent Development', 'Data Analyst', 'Full Stack Development', 'Python Automation',
  'UI/UX Design', 'DevOps & Cloud', 'Mobile App Development', 'Cybersecurity', 'Digital Marketing',
];

const catalogueTracks: [RegExp, string][] = [
  [/^(ai\b|artificial intelligence|machine learning|generative ai)/, 'AI Agent Development'],
  [/^data analy/, 'Data Analyst'],
  [/^full stack/, 'Full Stack Development'],
  [/^python/, 'Python Automation'],
  [/^(ui ux|ux ui|user experience)/, 'UI/UX Design'],
  [/^(devops|cloud)/, 'DevOps & Cloud'],
  [/^(mobile|android|flutter)/, 'Mobile App Development'],
  [/^cyber/, 'Cybersecurity'],
  [/^digital marketing/, 'Digital Marketing'],
];

export function enrollmentTrack(raw?: string | null): string {
  const key = (raw || '').trim().toLowerCase().replace(/[-/_]+/g, ' ');
  return catalogueTracks.find(([pattern]) => pattern.test(key))?.[1] || '';
}
