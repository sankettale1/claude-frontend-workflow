<?php
/**
 * Create or reconcile one test node that renders one component.
 *
 * A component is a paragraph type (placed in a paragraph field) or a custom block type
 * (placed as an inline block in a Layout Builder override). The type name decides which.
 *
 * Not run directly. test_node.py prepends $cfg (decoded from JSON) and runs this file
 * through `ddev drush php:eval`. $cfg keys:
 *   type         paragraph or block type to render, e.g. "stats_highlight" or "banner"
 *   kind         "paragraph", "block" or empty to decide from the type name
 *   set          fields to set on the paragraph or block, e.g. {"paragraph_view_mode": "statement"};
 *                for a block, "view_mode" is the view mode of the placed block instead
 *   titlePrefix  title prefix, e.g. "[FE workflow test] "
 *   host         {"bundle": node type, "field": paragraph reference field} or empty to detect
 *   layoutHost   node type for Layout Builder pages, or empty to detect: a generic page type
 *                (name with component, landing or builder, then page) first, then the type with
 *                the most custom layouts
 *   referenceNode  optional node id whose field_domain_access is copied (public access)
 *   languages    extra translations to create, e.g. ["ar"]
 *   content      optional {"fields": {...}}: the values to show (for example the texts and icons
 *                from Figma). The paragraph or block is then built from these values instead of
 *                copied, and on an existing node it replaces the one there. Values per field type:
 *                text: a string (HTML allowed); list, string, number, boolean: the value;
 *                link: a URL or {"uri", "title"}; image or media: {"file": path, "alt": text}
 *                (path relative to the project); paragraphs: a list of {"type", "fields"}.
 *                A list gives several values.
 *   rootFromDrupal  the project folder relative to the Drupal root, for content file paths
 *   list         true to print the types that can be rendered, and change nothing
 *
 * Prints one JSON object. Existing nodes are reconciled (published, domain access,
 * translations) and reused, so running it twice never creates a duplicate.
 */

$etm = \Drupal::entityTypeManager();
$fm = \Drupal::service('entity_field.manager');
$type = $cfg['type'];
$set = $cfg['set'] ?? [];
$langs = $cfg['languages'] ?? [];
$label = trim($type . ' ' . implode(' ', array_values($set)));
$title = $cfg['titlePrefix'] . $label;

$paragraph_hosts = [];
if ($etm->hasDefinition('paragraph')) {
  $only = $cfg['host']['bundle'] ?? NULL;
  foreach (\Drupal::service('entity_type.bundle.info')->getBundleInfo('node') as $bundle => $info) {
    if ($only && $bundle !== $only) {
      continue;
    }
    foreach ($fm->getFieldDefinitions('node', $bundle) as $name => $def) {
      if ($def->getType() !== 'entity_reference_revisions' || $def->getSetting('target_type') !== 'paragraph') {
        continue;
      }
      if (!empty($cfg['host']['field']) && $name !== $cfg['host']['field']) {
        continue;
      }
      $paragraph_hosts[] = ['bundle' => $bundle, 'field' => $name,
        'targets' => array_keys($def->getSetting('handler_settings')['target_bundles'] ?? [])];
    }
  }
}

$layout_hosts = [];
if (\Drupal::moduleHandler()->moduleExists('layout_builder')) {
  $db = \Drupal::database();
  foreach (\Drupal::service('entity_type.bundle.info')->getBundleInfo('node') as $bundle => $info) {
    $display = $etm->getStorage('entity_view_display')->load("node.$bundle.default");
    if (!$display || !$display->getThirdPartySetting('layout_builder', 'enabled')
        || !$display->getThirdPartySetting('layout_builder', 'allow_custom')
        || !isset($fm->getFieldDefinitions('node', $bundle)['layout_builder__layout'])) {
      continue;
    }
    $used = 0;
    if ($db->schema()->tableExists('node__layout_builder__layout')) {
      $used = (int) $db->query('SELECT COUNT(DISTINCT entity_id) FROM {node__layout_builder__layout} WHERE bundle = :b',
        [':b' => $bundle])->fetchField();
    }
    $neutral = preg_match('/component|landing|builder/', $bundle) ? 2 : (preg_match('/page/', $bundle) ? 1 : 0);
    $layout_hosts[$bundle] = $neutral * 1000000 + $used;
  }
  arsort($layout_hosts);
  if (!empty($cfg['layoutHost'])) {
    if (!isset($layout_hosts[$cfg['layoutHost']])) {
      throw new \RuntimeException("testNodes.layoutContentType '{$cfg['layoutHost']}' does not allow Layout Builder overrides. Node types that do: " . (implode(', ', array_keys($layout_hosts)) ?: 'none') . '.');
    }
    $layout_hosts = [$cfg['layoutHost'] => $layout_hosts[$cfg['layoutHost']]];
  }
}
$block_types = $etm->hasDefinition('block_content')
  ? array_keys($etm->getStorage('block_content_type')->loadMultiple()) : [];

if ($cfg['list']) {
  $best = NULL;
  foreach ($paragraph_hosts as $h) {
    if ($best === NULL || count($h['targets']) > count($best['targets'])) {
      $best = $h;
    }
  }
  echo json_encode([
    'host' => $best ? ['bundle' => $best['bundle'], 'field' => $best['field']] : NULL,
    'types' => $best ? $best['targets'] : [],
    'layout' => $layout_hosts ? ['bundle' => array_key_first($layout_hosts), 'blockTypes' => $block_types] : NULL,
  ]) . PHP_EOL;
  return;
}

$paragraph_match = NULL;
foreach ($paragraph_hosts as $h) {
  if (in_array($type, $h['targets'], TRUE) && ($paragraph_match === NULL || count($h['targets']) > count($paragraph_match['targets']))) {
    $paragraph_match = $h;
  }
}
$kind = $cfg['kind'] ?? '';
if (!$kind) {
  $kind = $paragraph_match ? 'paragraph' : (in_array($type, $block_types, TRUE) ? 'block' : '');
}
if ($kind === 'paragraph' && !$paragraph_match) {
  $where = array_map(function ($h) { return $h['bundle'] . '.' . $h['field'] . ' (' . implode(', ', $h['targets']) . ')'; }, $paragraph_hosts);
  throw new \RuntimeException("Paragraph type '$type' is not accepted by any paragraph field. Paragraph fields: " . (implode('; ', $where) ?: 'none') . '. A component that is a view mode of a paragraph needs that paragraph type plus --set paragraph_view_mode=<mode>.');
}
if ($kind === 'block' && (!in_array($type, $block_types, TRUE) || !$layout_hosts)) {
  throw new \RuntimeException(!$layout_hosts
    ? "Block type '$type' needs a node type with Layout Builder overrides (\"Allow each content item to have its layout customized\"); none found."
    : "'$type' is not a custom block type. Block types: " . implode(', ', $block_types) . '.');
}
if (!$kind) {
  $ptypes = [];
  foreach ($paragraph_hosts as $h) {
    $ptypes = array_merge($ptypes, $h['targets']);
  }
  throw new \RuntimeException("'$type' is not a paragraph type in a paragraph field, nor a custom block type."
    . ' Paragraph types: ' . (implode(', ', array_unique($ptypes)) ?: 'none') . '.'
    . ' Block types' . ($layout_hosts ? '' : ' (no Layout Builder page type, so blocks cannot be placed)') . ': ' . (implode(', ', $block_types) ?: 'none') . '.'
    . ' A component that is a view mode needs its type plus --set paragraph_view_mode=<mode> (paragraph) or --set view_mode=<mode> (block).');
}

if ($kind === 'paragraph') {
  $host_bundle = $paragraph_match['bundle'];
  $host_field = $paragraph_match['field'];
}
else {
  $host_bundle = array_key_first($layout_hosts);
  $host_field = 'layout_builder__layout';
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
$common = [
  'type' => $type,
  'kind' => $kind,
  'title' => $title,
  'host' => ['bundle' => $host_bundle, 'field' => $host_field],
  'domainFrom' => $domain_from,
  'domainModule' => \Drupal::moduleHandler()->moduleExists('domain'),
];
if (!empty($cfg['dryRun'])) {
  echo json_encode($common + [
    'nid' => $nodes ? (int) reset($nodes)->id() : NULL,
    'source' => $nodes ? 'existing' : 'would-create',
    'action' => $nodes ? 'would reuse and reconcile' : 'would create',
    'languages' => $langs,
    'path' => $nodes ? reset($nodes)->toUrl()->toString() : NULL,
    'dryRun' => TRUE,
  ]) . PHP_EOL;
  return;
}

$default_langcode = \Drupal::languageManager()->getDefaultLanguage()->getId();

$content = $cfg['content'] ?? NULL;
$proot = realpath(DRUPAL_ROOT . '/' . ($cfg['rootFromDrupal'] ?? '.')) ?: DRUPAL_ROOT;

$text_format = function () {
  $formats = filter_formats();
  foreach (['basic_html', 'full_html', 'restricted_html'] as $id) {
    if (isset($formats[$id])) {
      return $id;
    }
  }
  return filter_default_format();
};

$make_file = function ($path) use ($proot, $etm) {
  $abs = (strpos($path, '/') === 0) ? $path : $proot . '/' . $path;
  if (!is_file($abs)) {
    throw new \Exception('content file not found: ' . $path);
  }
  $fs = \Drupal::service('file_system');
  $dir = 'public://fe-workflow';
  $fs->prepareDirectory($dir, \Drupal\Core\File\FileSystemInterface::CREATE_DIRECTORY | \Drupal\Core\File\FileSystemInterface::MODIFY_PERMISSIONS);
  $mode = class_exists('\Drupal\Core\File\FileExists') ? \Drupal\Core\File\FileExists::Replace : 1;
  $uri = $fs->copy($abs, $dir . '/' . basename($abs), $mode);
  $files = $etm->getStorage('file')->loadByProperties(['uri' => $uri]);
  if ($files) {
    return reset($files);
  }
  $file = $etm->getStorage('file')->create(['uri' => $uri, 'status' => 1]);
  $file->save();
  return $file;
};

$apply = function ($entity, array $fields) use (&$apply, $etm, $text_format, $make_file) {
  foreach ($fields as $name => $value) {
    if (!$entity->hasField($name)) {
      $names = array_filter(array_keys($entity->getFieldDefinitions()), function ($n) { return strpos($n, 'field_') === 0 || $n === 'body'; });
      throw new \Exception($entity->bundle() . ' has no field ' . $name . ' (fields: ' . implode(', ', $names) . ')');
    }
    $def = $entity->getFieldDefinition($name);
    $type = $def->getType();
    $target = $def->getSetting('target_type');
    $list = is_array($value) && array_keys($value) === range(0, count($value) - 1);
    $values = $list ? $value : [$value];
    $items = [];
    foreach ($values as $v) {
      if ($type === 'entity_reference_revisions') {
        $child = $etm->getStorage($target)->create(['type' => $v['type']]);
        $apply($child, $v['fields'] ?? []);
        $items[] = $child;
      }
      elseif (in_array($type, ['text', 'text_long', 'text_with_summary'], TRUE)) {
        $items[] = is_array($v) ? $v : ['value' => $v, 'format' => $text_format()];
      }
      elseif ($type === 'image') {
        $items[] = ['target_id' => $make_file($v['file'])->id(), 'alt' => $v['alt'] ?? ''];
      }
      elseif ($type === 'file') {
        $items[] = ['target_id' => $make_file($v['file'])->id(), 'display' => 1];
      }
      elseif ($type === 'entity_reference' && $target === 'media' && is_array($v)) {
        $bundles = array_values($def->getSetting('handler_settings')['target_bundles'] ?? []) ?: ['image'];
        $mtype = $etm->getStorage('media_type')->load($bundles[0]);
        $source_field = $mtype->getSource()->getSourceFieldDefinition($mtype)->getName();
        $file = $make_file($v['file']);
        $media = $etm->getStorage('media')->create([
          'bundle' => $mtype->id(),
          'name' => $v['alt'] ?? basename($file->getFileUri()),
          $source_field => ['target_id' => $file->id(), 'alt' => $v['alt'] ?? ''],
          'status' => 1,
        ]);
        $media->save();
        $items[] = ['target_id' => $media->id()];
      }
      elseif ($type === 'entity_reference' && $target === 'taxonomy_term' && !is_numeric($v)) {
        $bundles = array_values($def->getSetting('handler_settings')['target_bundles'] ?? []);
        $props = ['name' => $v] + ($bundles ? ['vid' => $bundles] : []);
        $terms = $etm->getStorage('taxonomy_term')->loadByProperties($props);
        if (!$terms) {
          throw new \Exception("$name: no term named '$v'");
        }
        $items[] = ['target_id' => reset($terms)->id()];
      }
      elseif ($type === 'link') {
        $uri = is_array($v) ? ($v['uri'] ?? '') : $v;
        if (strpos($uri, '/') === 0) {
          $uri = 'internal:' . $uri;
        }
        $items[] = ['uri' => $uri, 'title' => is_array($v) ? ($v['title'] ?? '') : ''];
      }
      else {
        $items[] = $v;
      }
    }
    $entity->set($name, $items);
  }
};
if ($nodes && !$content) {
  $node = reset($nodes);
  $source = 'existing';
}
elseif ($kind === 'paragraph') {
  $pstorage = $etm->getStorage('paragraph');
  $ids = $content ? [] : $pstorage->getQuery()->condition('type', $type)->accessCheck(FALSE)->sort('id', 'DESC')->range(0, 1)->execute();
  if ($content) {
    $para = $pstorage->create(['type' => $type]);
    $apply($para, $content['fields'] ?? []);
    $source = 'content';
  }
  elseif ($ids) {
    $para = $pstorage->load(reset($ids))->createDuplicate();
    $source = 'copied';
  }
  else {
    $para = $pstorage->create(['type' => $type]);
    $source = 'empty';
  }
  foreach ($set as $field => $value) {
    $para->set($field, $value);
  }
  $para->save();
  if ($nodes) {
    $node = reset($nodes);
    $node->set($host_field, [$para]);
  }
  else {
    $node = $etm->getStorage('node')->create([
      'type' => $host_bundle,
      'title' => $title,
      'langcode' => $default_langcode,
      $host_field => [$para],
    ]);
  }
}
else {
  $bstorage = $etm->getStorage('block_content');
  $ids = $content ? [] : $bstorage->getQuery()->condition('type', $type)->accessCheck(FALSE)
    ->sort('reusable', 'ASC')->sort('id', 'DESC')->range(0, 1)->execute();
  if ($content) {
    $block = $bstorage->create(['type' => $type]);
    $apply($block, $content['fields'] ?? []);
    $source = 'content';
  }
  elseif ($ids) {
    $block = $bstorage->load(reset($ids))->createDuplicate();
    foreach ($block->getFields() as $items) {
      if ($items->getFieldDefinition()->getType() === 'entity_reference_revisions'
          && $items->getSetting('target_type') === 'paragraph') {
        foreach ($items as $delta => $item) {
          if ($item->entity && !$item->entity->isNew()) {
            $items[$delta] = $item->entity->createDuplicate();
          }
        }
      }
    }
    $source = 'copied';
  }
  else {
    $block = $bstorage->create(['type' => $type]);
    $source = 'empty';
  }
  $block->set('info', $title);
  $block->setNonReusable();
  foreach ($set as $field => $value) {
    if ($field !== 'view_mode') {
      $block->set($field, $value);
    }
  }
  $component = new \Drupal\layout_builder\SectionComponent(\Drupal::service('uuid')->generate(), 'content', [
    'id' => 'inline_block:' . $type,
    'label' => $title,
    'label_display' => 0,
    'provider' => 'layout_builder',
    'view_mode' => $set['view_mode'] ?? 'full',
    'block_revision_id' => NULL,
    'block_serialized' => serialize($block),
    'context_mapping' => [],
  ]);
  if ($nodes) {
    $node = reset($nodes);
  }
  else {
    $node = $etm->getStorage('node')->create([
      'type' => $host_bundle,
      'title' => $title,
      'langcode' => $default_langcode,
      'status' => 0,
    ]);
    $node->save();
  }
  $node->set($host_field, [['section' => new \Drupal\layout_builder\Section('layout_onecol', [], [$component])]]);
}

if ($domains !== NULL && $node->hasField('field_domain_access')) {
  $node->set('field_domain_access', $domains);
}
if ($node->hasField('moderation_state')) {
  $node->set('moderation_state', 'published');
}
$node->setPublished();
$node->save();

$copy_host = $node->getFieldDefinition($host_field)->isTranslatable();
foreach ($langs as $lang) {
  if ($node->hasTranslation($lang)) {
    $tr = $node->getTranslation($lang);
  }
  else {
    $tr = $node->addTranslation($lang, ['title' => $title . ' (' . $lang . ')']);
    if ($copy_host) {
      $tr->set($host_field, $node->get($host_field)->getValue());
    }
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

$paths = [];
foreach ($langs as $lang) {
  $paths[$lang] = $node->getTranslation($lang)->toUrl()->toString();
}
echo json_encode($common + [
  'nid' => (int) $node->id(),
  'created' => !$nodes,
  'source' => $source,
  'languages' => array_values(array_keys($node->getTranslationLanguages())),
  'path' => $node->toUrl()->toString(),
  'paths' => $paths,
]) . PHP_EOL;
