<?php
/**
 * Existing ACF field groups for the Classicco theme.
 *
 * This is a representative example of the theme's own ACF convention. WP Dev Pod
 * reads it to confirm the theme uses ACF and to match the registration style.
 *
 * @package classicco
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

/**
 * Register a "Page Hero" field group (existing theme feature).
 */
function classicco_register_page_hero_fields() {
	if ( ! function_exists( 'acf_add_local_field_group' ) ) {
		return;
	}

	acf_add_local_field_group(
		array(
			'key'      => 'group_classicco_page_hero',
			'title'    => __( 'Page Hero', 'classicco' ),
			'fields'   => array(
				array(
					'key'   => 'field_classicco_hero_heading',
					'label' => __( 'Heading', 'classicco' ),
					'name'  => 'hero_heading',
					'type'  => 'text',
				),
				array(
					'key'   => 'field_classicco_hero_image',
					'label' => __( 'Background Image', 'classicco' ),
					'name'  => 'hero_image',
					'type'  => 'image',
				),
			),
			'location' => array(
				array(
					array(
						'param'    => 'post_type',
						'operator' => '==',
						'value'    => 'page',
					),
				),
			),
		)
	);
}
add_action( 'acf/init', 'classicco_register_page_hero_fields' );
