# Documentation sources

To contribute a guide or integration to [docs.notte.cc](https://docs.notte.cc),
edit [the site content](../site/content/docs) and follow the
[content guide](../site/CONTENT_GUIDE.md). For a new page, add its path to
[the navigation](../site/content/nav.json).

## Update a reference

The site builds SDK and CLI pages from the reference sources in this directory.
For example, the [Python session introduction](sdk-reference/manual/session.mdx)
appears at the top of the [Python sessions page](https://docs.notte.cc/docs/reference/python/session).

Edit generated content at its source. For SDK methods, update the SDK
documentation and regenerate the reference. For CLI commands, update the
CLI and regenerate the [CLI reference](cli-reference) from the pinned CLI
revision. For examples marked with a tester path, edit the [tester](testers)
and run `make sniptest` from the repository root.

Follow the [site setup instructions](../site/README.md), then run `pnpm check`
in `docs/site` and check the rendered page in the pull request preview.
