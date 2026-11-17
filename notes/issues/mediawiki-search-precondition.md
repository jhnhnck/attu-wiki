MediaWiki 1.44 `Special:Search` throws `PreconditionException` when a result row's `(page_namespace, page_title)` cannot be reconstructed into a proper Title. the 1.46.2 source includes the guard described below, so the upgrade retires our local patch.

## affected version

MediaWiki 1.44 (REL1_44).

## summary

`Special:Search` triggers a `Wikimedia\Assert\PreconditionException` when the `SearchMySQL` result set contains rows whose `(page_namespace, page_title)` cannot be reconstructed into a proper Title. example: a page whose `page_title` begins with the textual prefix of a custom namespace defined later, so `page_namespace = 0` but `Title::makeTitle(0, 'Record:_Foo')->canExist()` is false.

## stack trace

```
PreconditionException: This Title instance does not represent a proper page, but merely a link target.
#0 Wikimedia\Assert\Assert::precondition           includes/title/Title.php:3830
#1 Title->assertProperPage                         includes/title/Title.php:3813
#2 Title->getId                                    includes/Revision/RevisionStore.php:1841
#3 RevisionStore->ensureRevisionRowMatchesPage     includes/Revision/RevisionStore.php:1746
#4 RevisionStore->newRevisionFromRowAndSlots       includes/Revision/RevisionStore.php:1622
#5 RevisionStore->newRevisionFromRow               includes/Revision/RevisionStore.php:2360
#6 RevisionStore->loadRevisionFromConds            includes/Revision/RevisionStore.php:1306
#7 RevisionStore->getRevisionByTitle               includes/search/RevisionSearchResultTrait.php:52
#8 RevisionSearchResult->initFromTitle             includes/search/RevisionSearchResult.php:18
... up through SearchEngine->maybePaginate / SpecialSearch->showResults
```

## reproduction

1. define a custom namespace, e.g. `$wgExtraNamespaces[102] = 'Record'`
1. create a page with `page_namespace = 0` and `page_title = 'Record:_Foo'` (e.g. via raw SQL, or by importing a dump from before the namespace was defined)
1. run a search whose result set is large enough to include that row (e.g. `?limit=500&profile=all&search=<term-matching-the-row>`)
1. `Special:Search` returns HTTP 500

## expected behavior

a row whose Title cannot be reconstructed should be treated like any other broken or missing-revision row (`isBrokenTitle()`, `isMissingRevision()`), not throw a fatal precondition exception that takes the whole page down.

## suggested fix

guard the body of `RevisionSearchResultTrait::initFromTitle` with `$title->canExist()` so that downstream `getRevisionByTitle` is only attempted on Titles that can plausibly map to a page row. the existing `isMissingRevision()` flow then handles the case correctly.

```diff
 protected function initFromTitle( $title ) {
     $this->mTitle = $title;
-    if ( $title !== null ) {
+    if ( $title !== null && $title->canExist() ) {
```

## local mitigation

the 1.44 build carried `patches/search-skip-invalid-title.patch`. in 1.46.2, `includes/Search/RevisionSearchResult.php::initFromTitle()` already checks both null and `canExist()` before loading the revision. the replacement build uses that upstream guard.

## see also

- [drafts-stash-not-the-cause.md](drafts-stash-not-the-cause.md) - other upstream MediaWiki 1.44 issue captured here
- [1.46 compatibility evidence](../../.claude/plans/mediawiki-1-46/compatibility.md) - patch retirement and regression checks

---

## metadata

```yaml
last_updated: 17 November 2026
```
