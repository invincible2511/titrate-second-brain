/** What is special about this site. Everything else in web/ is shared, apart from src/home/. */
export default {
	name: 'Titrate Second Brain',
	repo: 'invincible2511/titrate-second-brain',
	base: '/titrate-second-brain',
	description: 'Local memory for Claude Code and other AI tools, kept as Markdown files you own. No account, no cloud, free.',
	/** Where version numbers come from: 'release' asks GitHub, 'changelog' reads CHANGELOG.md, null shows none. */
	version: null,
	edit: true,
	nav: [
		{ label: 'Use it today', to: 'use-it-today/' },
		{ label: 'How it works', to: 'how-it-works/' },
		{ label: 'Questions', to: 'questions/' },
	],
	sidebar: [
		{ label: 'Use it today', slug: 'use-it-today' },
		{ label: 'How it works', slug: 'how-it-works' },
		{ label: 'Questions', slug: 'questions' },
	],
};
