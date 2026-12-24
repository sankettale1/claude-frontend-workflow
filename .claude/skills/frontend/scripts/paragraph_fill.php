<?php
/**
 * Fill empty paragraphs on test nodes with sample content, so every component renders.
 *
 * Normally run by test_node.py, which sets $fillcfg before this file:
 *   types   paragraph types to fill, e.g. ['stats_highlight']
 *   field   the host node's paragraph field, e.g. 'field_builder'
 *   titles  optional map type => exact test node title (variants use their own title)
 *
 * For each type, finds the paragraph of that type on the test node with that title and
 * fills its empty fields:
 *   text and strings get sample text, links get example.org, list fields get their first
 *   allowed value, taxonomy and subqueue references get the first existing entity, and
 *   required paragraph references get up to two child items built the same way.
 * Files are reused only when the site already has one; nothing is uploaded.
 * Prints one line per type: the fields filled and the fields that stayed empty.
 */

use Drupal\paragraphs\Entity\Paragraph;

$etm = \Drupal::entityTypeManager();
$fm = \Drupal::service('entity_field.manager');
$prefix = '[FE workflow test] ';
$types = $fillcfg['types'];
$host_field = $fillcfg['field'];
$titles = $fillcfg['titles'] ?? [];

$first_id = function (string $entity_type, string $bundle_key, array $bundles) use ($etm) {
  foreach ($bundles as $bundle) {
    $ids = $etm->getStorage($entity_type)->getQuery()->condition($bundle_key, $bundle)->accessCheck(FALSE)->range(0, 1)->execute();
    if ($ids) {
      return reset($ids);
    }
  }
  return NULL;
};

$fill = function (Paragraph $p, int $depth) use (&$fill, $fm, $etm, $first_id) {
  $filled = [];
  $empty = [];
  foreach ($fm->getFieldDefinitions('paragraph', $p->bundle()) as $name => $def) {
    if (strpos($name, 'field_') !== 0 || !$p->hasField($name) || !$p->get($name)->isEmpty()) {
      continue;
    }
    $type = $def->getType();
    $value = NULL;
    $settings = $def->getSettings();
    $targets = $def->getSetting('handler_settings')['target_bundles'] ?? [];
    switch ($type) {
      case 'string':
      case 'string_long':
        $value = 'Test ' . str_replace('_', ' ', $name);
        break;
      case 'text':
      case 'text_long':
      case 'text_with_summary':
        $value = ['value' => '<p>Test ' . str_replace('_', ' ', $name) . ' text for layout checks.</p>', 'format' => 'basic_html'];
        break;
      case 'link':
        $value = ['uri' => 'https://example.org/test', 'title' => 'Test link'];
        break;
      case 'list_string':
      case 'list_integer':
      case 'list_float':
        $allowed = $def->getFieldStorageDefinition()->getSetting('allowed_values') ?? [];
        if ($allowed) {
          $value = array_key_first($allowed);
        }
        break;
      case 'integer':
        $value = 1;
        break;
      case 'entity_reference':
        $target = $def->getSetting('target_type');
        if ($target === 'taxonomy_term') {
          $id = $first_id('taxonomy_term', 'vid', $targets ? array_keys($targets) : []);
          $value = $id ? ['target_id' => $id] : NULL;
        }
        elseif ($target === 'entity_subqueue') {
          $id = $first_id('entity_subqueue', 'queue', $targets ? array_keys($targets) : []);
          $value = $id ? [['target_id' => $id]] : NULL;
        }
        break;
      case 'file':
        $ids = $etm->getStorage('file')->getQuery()->accessCheck(FALSE)->range(0, 1)->execute();
        $value = $ids ? [['target_id' => reset($ids)]] : NULL;
        break;
      case 'entity_reference_revisions':
        if ($depth < 2 && $targets) {
          $child_bundle = array_key_first($targets);
          $children = [];
          for ($i = 0; $i < 2; $i++) {
            $child = Paragraph::create(['type' => $child_bundle]);
            $fill($child, $depth + 1);
            $child->save();
            $children[] = $child;
            if (!$def->getFieldStorageDefinition()->isMultiple()) {
              break;
            }
          }
          $p->set($name, $children);
          $filled[] = $name;
        }
        continue 2;
    }
    if ($value !== NULL) {
      $p->set($name, $value);
      $filled[] = $name;
    }
    elseif ($def->isRequired() || in_array($type, ['string', 'text_long', 'link'], TRUE)) {
      $empty[] = $name;
    }
  }
  return ['filled' => $filled, 'empty' => $empty];
};

foreach ($types as $type) {
  $title = $titles[$type] ?? $prefix . $type;
  $nids = \Drupal::entityQuery('node')->condition('title', $title)->accessCheck(FALSE)->execute();
  if (!$nids) {
    echo "$type: no test node\n";
    continue;
  }
  $node = $etm->getStorage('node')->load(reset($nids));
  $result = ['filled' => [], 'empty' => []];
  foreach ($node->get($host_field)->referencedEntities() as $para) {
    if ($para->bundle() !== $type) {
      continue;
    }
    $r = $fill($para, 0);
    $para->save();
    $result = $r;
  }
  echo "$type: filled [" . implode(', ', $result['filled']) . "]" . ($result['empty'] ? " still empty [" . implode(', ', $result['empty']) . "]" : '') . "\n";
}
