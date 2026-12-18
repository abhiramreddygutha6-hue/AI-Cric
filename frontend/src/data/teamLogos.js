const logo = (id, canonicalName, code, c1, c2, aliases = [], titles = []) => ({
  id,
  canonicalName,
  code,
  c1,
  c2,
  aliases,
  titles,
  logoPath: `${import.meta.env.BASE_URL}assets/logos/${id}.png`,
})

// Stable franchise IDs are used for mapping; numeric database IDs are installation-specific.
// IPL title years are recorded through the 2026 season.
export const IPL_TEAMS = [
  logo('chennai-super-kings', 'Chennai Super Kings', 'CSK', '#F9CD05', '#0B4EA2', ['CSK'], [2010, 2011, 2018, 2021, 2023]),
  logo('delhi-capitals', 'Delhi Capitals', 'DC', '#17449B', '#EF1B23', ['DC']),
  logo('gujarat-titans', 'Gujarat Titans', 'GT', '#1C2E4A', '#B08D57', ['GT'], [2022]),
  logo('kolkata-knight-riders', 'Kolkata Knight Riders', 'KKR', '#3A225D', '#D4AF37', ['KKR'], [2012, 2014, 2024]),
  logo('lucknow-super-giants', 'Lucknow Super Giants', 'LSG', '#1BA1E2', '#F57C00', ['LSG']),
  logo('mumbai-indians', 'Mumbai Indians', 'MI', '#004BA0', '#D1AB3E', ['MI'], [2013, 2015, 2017, 2019, 2020]),
  logo('punjab-kings', 'Punjab Kings', 'PBKS', '#D71920', '#C0C0C0', ['PBKS']),
  logo('rajasthan-royals', 'Rajasthan Royals', 'RR', '#EA1A85', '#254AA5', ['RR'], [2008]),
  logo('royal-challengers-bengaluru', 'Royal Challengers Bengaluru', 'RCB', '#C8102E', '#E8B923', ['Royal Challengers Bangalore'], [2025, 2026]),
  logo('sunrisers-hyderabad', 'Sunrisers Hyderabad', 'SRH', '#F26522', '#1B1B1B', ['SRH'], [2016]),
  logo('deccan-chargers', 'Deccan Chargers', 'DCH', '#1F3A93', '#D9A441', [], [2009]),
  logo('gujarat-lions', 'Gujarat Lions', 'GL', '#F26B21', '#1B1B1B'),
  logo('kochi-tuskers-kerala', 'Kochi Tuskers Kerala', 'KTK', '#F58220', '#5B2A86'),
  logo('pune-warriors-india', 'Pune Warriors India', 'PWI', '#2BB5E8', '#1B1B1B', ['Pune Warriors']),
  logo('rising-pune-supergiant', 'Rising Pune Supergiant', 'RPS', '#6C2F8F', '#E7A33B', ['Rising Pune Supergiants']),
]

export const LEGACY_TEAM_LOGOS = [
  logo('delhi-daredevils', 'Delhi Daredevils', 'DD', '#17449B', '#EF1B23'),
  logo('kings-xi-punjab', 'Kings XI Punjab', 'KXIP', '#D71920', '#C0C0C0'),
  logo('sahara-pune-warriors', 'Sahara Pune Warriors', 'SPW', '#2BB5E8', '#1B1B1B'),
]

export const OTHER_TEAM_LOGOS = [
  logo('gujarat-giants', 'Gujarat Giants', 'GG', '#F26B21', '#1B1B1B'),
]

export const TEAM_LOGOS = [...IPL_TEAMS, ...LEGACY_TEAM_LOGOS, ...OTHER_TEAM_LOGOS]

const byId = new Map()
const byName = new Map()

for (const team of TEAM_LOGOS) {
  for (const id of [team.id, team.code]) byId.set(id.toLowerCase(), team)
  for (const name of [team.canonicalName, ...team.aliases]) byName.set(name.trim().toLowerCase(), team)
}

export function getTeamLogo(teamId, name) {
  const id = teamId == null ? '' : String(teamId).trim().toLowerCase()
  const normalizedName = typeof name === 'string' ? name.trim().toLowerCase() : ''
  return byId.get(id) || byName.get(normalizedName) || null
}
