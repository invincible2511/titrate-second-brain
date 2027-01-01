/** What is special about this site. Everything else in web/ is shared, apart from src/home/. */
export default {
	name: 'Titrate Second Brain',
	repo: 'invincible2511/titrate-second-brain',
	base: '/titrate-second-brain',
	description: 'Local memory for Claude Code and other AI tools, kept as Markdown files you own. No account, no cloud, free.',
	/** Where version numbers come from: 'release' asks GitHub, 'changelog' reads CHANGELOG.md, null shows none. */
	version: 'release',
	edit: true,
	/** Pages that moved; the old addresses were public. */
	redirects: { '/use-it-today/': 'get-started/', '/how-it-works/': 'concepts/how-it-works/' },
	nav: [
		{ label: 'Get started', to: 'get-started/' },
		{ label: 'Guides', to: 'guides/save-and-find/' },
		{ label: 'How it works', to: 'concepts/how-it-works/' },
		{ label: 'Questions', to: 'questions/' },
		{ label: 'Download', to: 'download/' },
	],
	sidebar: [
		{ label: 'Get started', slug: 'get-started' },
		{ label: 'Download', slug: 'download' },
		{ label: 'How it compares', slug: 'comparison' },
		{ label: 'Questions', slug: 'questions' },
		{
			label: 'Guides',
			items: [
				{ label: 'Connect your AI tools', slug: 'guides/connect-your-tools' },
				{ label: 'Save and find notes', slug: 'guides/save-and-find' },
				{ label: 'Search by meaning', slug: 'guides/search-by-meaning' },
				{ label: 'The notes window', slug: 'guides/notes-window' },
				{ label: 'Notes you already have', slug: 'guides/existing-notes' },
				{ label: 'Projects and teams', slug: 'guides/projects-and-teams' },
				{ label: 'Review and back up', slug: 'guides/review-and-back-up' },
				{ label: 'Windows and WSL', slug: 'guides/windows-and-wsl' },
				{ label: 'Troubleshooting', slug: 'guides/troubleshooting' },
				{ label: 'Uninstall', slug: 'guides/uninstall' },
			],
		},
		{
			label: 'Reference',
			items: [
				{ label: 'Commands', slug: 'reference/commands' },
				{ label: 'Settings and files', slug: 'reference/settings' },
				{ label: 'MCP tools', slug: 'reference/mcp-tools' },
			],
		},
		{
			label: 'Concepts',
			items: [
				{ label: 'How it works', slug: 'concepts/how-it-works' },
				{ label: 'How accuracy is measured', slug: 'concepts/accuracy' },
				{ label: 'Security model', slug: 'concepts/security' },
			],
		},
		{ label: 'Changelog', slug: 'project/changelog' },
	],
};
