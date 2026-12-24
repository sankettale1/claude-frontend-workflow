<?php
/**
 * Create or reconcile one test node that renders one paragraph type.
 *
 * Not run directly. test_node.py prepends $cfg (decoded from JSON) and runs this file
 * through `ddev drush php:eval`. $cfg keys:
 *   type         paragraph type to render, e.g. "stats_highlight"
 *   set          top-level paragraph fields to set, e.g. {"paragraph_view_mode": "statement"}
 *   titlePrefix  title prefix, e.g. "[FE workflow test] "
 *   host         {"bundle": node type, "field": paragraph reference field} or empty to detect
 *   referenceNode  optional node id whose field_domain_access is copied (public access)
 *   languages    extra translations to create, e.g. ["ar"]
 *   list         true to print the paragraph types the host field accepts, and change nothing
 *
 * Prints one JSON object. Existing nodes are reconciled (published, domain access,
 * translations) and reused, so running it twice never creates a duplicate.
 */

use Drupal\paragraphs\Entity\Paragraph;

$etm = \Drupal::entityTypeManager();
$fm = \Drupal::service('entity_field.manager');
$type = $cfg['type'];
$set = $cfg['set'] ?? [];
$langs = $cfg['languages'] ?? [];
$label = trim($type . ' ' . implode(' ', array_values($set)));
$title = $cfg['titlePrefix'] . $label;
$host_bundle = $cfg['host']['bundle'] ?? NULL;
$host_field = $cfg['host']['field'] ?? NULL;

if (!$host_bundle) {
  $best = NULL;
  foreach (\Drupal::service('entity_type.bundle.info')->getBundleInfo('node') as $bundle => $info) {
    foreach ($fm->getFieldDefinitions('node', $bundle) as $name => $def) {
      if ($def->getType() !== 'entity_reference_revisions' || $def->getSetting('target_type') !== 'paragraph') {
        continue;
      }
      $targets = array_keys($def->getSetting('handler_settings')['target_bundles'] ?? []);
      $wanted = $cfg['list'] ? count($targets) : in_array($type, $targets, TRUE);
      if ($wanted && ($best === NULL || $cfg['list'] && count($targets) > $best['count'])) {
        $best = ['bundle' => $bundle, 'field' => $name, 'count' => count($targets), 'targets' => $targets];
      }
    }
  }
  if ($best === NULL) {
    throw new \RuntimeException("No node type holds paragraph type '$type'. Set testNodes.contentType and paragraphField in frontend.config.json.");
  }
  $host_bundle = $best['bundle'];
  $host_field = $best['field'];
}

if (!$cfg['list']) {
  $host_def = $fm->getFieldDefinitions('node', $host_bundle)[$host_field] ?? NULL;
  $accepted = $host_def ? array_keys($host_def->getSetting('handler_settings')['target_bundles'] ?? []) : [];
  if (!in_array($type, $accepted, TRUE)) {
    throw new \RuntimeException("Paragraph type '$type' is not accepted by $host_bundle.$host_field. Accepted types: " . implode(', ', $accepted) . '. A component that is a view mode of a paragraph needs that paragraph type plus --set paragraph_view_mode=<mode>.');
  }
}

if ($cfg['list']) {
  $def = $fm->getFieldDefinitions('node', $host_bundle)[$host_field];
  echo json_encode(['host' => ['bundle' => $host_bundle, 'field' => $host_field],
    'types' => array_values(array_keys($def->getSetting('handler_settings')['target_bundles'] ?? []))]) . PHP_EOL;
  return;
}

$domains = NULL;
$domain_from = NULL;
if (!empty($cfg['referenceNode'])) {
  $ref = $etm->getStorage('node')->load($cfg['referenceNode']);
  if ($ref && $ref->hasField('field_domain_access') && !$ref->get('field_domain_access')->isEmpty()) {
    $domains = $ref->get('field_domain_access')->getValue();
    $domain_from = (int) $ref->id();
  }
}
if ($domains === NULL) {
  $published = $etm->getStorage('node')->getQuery()->condition('type', $host_bundle)->condition('status', 1)
    ->sort('nid', 'DESC')->accessCheck(FALSE)->range(0, 50)->execute();
  foreach ($etm->getStorage('node')->loadMultiple($published) as $candidate) {
    if (!$candidate->hasField('field_domain_access') || $candidate->get('field_domain_access')->isEmpty()) {
      continue;
    }
    $values = $candidate->get('field_domain_access')->getValue();
    if ($domains === NULL || count($values) > count($domains)) {
      $domains = $values;
      $domain_from = (int) $candidate->id();
    }
  }
}

$nodes = $etm->getStorage('node')->loadByProperties(['type' => $host_bundle, 'title' => $title]);
if (!empty($cfg['dryRun'])) {
  echo json_encode([
    'type' => $type,
    'nid' => $nodes ? (int) reset($nodes)->id() : NULL,
    'title' => $title,
    'host' => ['bundle' => $host_bundle, 'field' => $host_field],
    'source' => $nodes ? 'existing' : 'would-create',
    'action' => $nodes ? 'would reuse and reconcile' : 'would create',
    'domainFrom' => $domain_from,
    'languages' => $langs,
    'dryRun' => TRUE,
  ]) . PHP_EOL;
  return;
}
if ($nodes) {
  $node = reset($nodes);
  $source = 'existing';
}
else {
  $pstorage = $etm->getStorage('paragraph');
  $ids = $pstorage->getQuery()->condition('type', $type)->accessCheck(FALSE)->sort('id', 'DESC')->range(0, 1)->execute();
  if ($ids) {
    $para = $pstorage->load(reset($ids))->createDuplicate();
    $source = 'copied';
  }
  else {
    $para = Paragraph::create(['type' => $type]);
    $source = 'empty';
  }
  foreach ($set as $field => $value) {
    $para->set($field, $value);
  }
  $para->save();
  $node = $etm->getStorage('node')->create([
    'type' => $host_bundle,
    'title' => $title,
    'langcode' => 'en',
    $host_field => [$para],
  ]);
}

if ($domains !== NULL && $node->hasField('field_domain_access')) {
  $node->set('field_domain_access', $domains);
}
if ($node->hasField('moderation_state')) {
  $node->set('moderation_state', 'published');
}
$node->setPublished();
$node->save();

foreach ($langs as $lang) {
  if ($node->hasTranslation($lang)) {
    $tr = $node->getTranslation($lang);
  }
  else {
    $tr = $node->addTranslation($lang, ['title' => $title . ' (' . $lang . ')']);
    $tr->set($host_field, $node->get($host_field)->getValue());
  }
  if ($domains !== NULL && $tr->hasField('field_domain_access')) {
    $tr->set('field_domain_access', $domains);
  }
  if ($tr->hasField('moderation_state')) {
    $tr->set('moderation_state', 'published');
  }
  $tr->setPublished();
  $tr->save();
}

echo json_encode([
  'type' => $type,
  'nid' => (int) $node->id(),
  'title' => $title,
  'host' => ['bundle' => $host_bundle, 'field' => $host_field],
  'source' => $source,
  'domainFrom' => $domain_from,
  'languages' => array_values(array_keys($node->getTranslationLanguages())),
]) . PHP_EOL;
