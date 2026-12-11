<?php
/**
 * Classicco theme functions.
 *
 * Classic theme setup. The function prefix "classicco_" is the project's naming
 * convention. This theme uses Advanced Custom Fields (ACF); WP Dev Pod detects
 * ACF usage and the prefix by scanning these files.
 *
 * @package classicco
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

/**
 * Basic theme setup.
 */
function classicco_setup() {
	add_theme_support( 'title-tag' );
	add_theme_support( 'post-thumbnails' );
	add_theme_support( 'automatic-feed-links' );
	register_nav_menus(
		array(
			'primary' => __( 'Primary Menu', 'classicco' ),
		)
	);
	load_theme_textdomain( 'classicco', get_template_directory() . '/languages' );
}
add_action( 'after_setup_theme', 'classicco_setup' );

/**
 * Enqueue styles and scripts.
 */
function classicco_enqueue_assets() {
	wp_enqueue_style(
		'classicco-style',
		get_stylesheet_uri(),
		array(),
		wp_get_theme()->get( 'Version' )
	);
}
add_action( 'wp_enqueue_scripts', 'classicco_enqueue_assets' );

// Load custom field groups and any generated block registrations.
require get_template_directory() . '/inc/acf-fields.php';

$classicco_blocks_dir = get_template_directory() . '/blocks';
if ( is_dir( $classicco_blocks_dir ) ) {
	foreach ( glob( $classicco_blocks_dir . '/*/fields.php' ) as $classicco_block_fields ) {
		require $classicco_block_fields;
	}
}
