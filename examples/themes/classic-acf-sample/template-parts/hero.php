<?php
/**
 * Page hero template part (existing theme feature).
 *
 * Shows the theme's ACF convention: get_field() reads with output escaped on
 * every echo. WP Dev Pod matches this style when generating new blocks.
 *
 * @package classicco
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

$hero_heading = get_field( 'hero_heading' );
$hero_image   = get_field( 'hero_image' );
?>
<section class="classicco-hero">
	<?php if ( ! empty( $hero_image['url'] ) ) : ?>
		<img class="classicco-hero__image" src="<?php echo esc_url( $hero_image['url'] ); ?>" alt="<?php echo esc_attr( $hero_image['alt'] ?? '' ); ?>" />
	<?php endif; ?>

	<?php if ( $hero_heading ) : ?>
		<h1 class="classicco-hero__heading"><?php echo esc_html( $hero_heading ); ?></h1>
	<?php endif; ?>
</section>
